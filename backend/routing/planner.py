"""Builds the trip plan: routes, checkpoints, risk and the recommendation."""
from datetime import timedelta

from . import services
from .geo import sample_checkpoints
from .risk import LEVEL_NAMES, NO_TRAVEL, SEVERE, HIGH, classify

ROUTE_LABELS = ["A", "B", "C"]
HEATMAP_HOURS = 49  # hours 0..48 after departure
HEATMAP_GRID = 10   # 10 x 10 points over the trip corridor


def _score_route(checkpoints):
    """Miles per risk level and the distance-weighted average risk.

    The stretch between two checkpoints gets the worse of its two ends, so a
    storm at either end is never ignored.
    """
    miles_by_level = [0.0] * len(LEVEL_NAMES)
    weighted = 0.0
    total = 0.0
    for a, b in zip(checkpoints, checkpoints[1:]):
        miles = b["mile"] - a["mile"]
        level = max(a["risk_level"], b["risk_level"])
        miles_by_level[level] += miles
        weighted += level * miles
        total += miles
    return miles_by_level, (weighted / total if total else 0.0)


def _recommend(routes):
    """Order from the brief: fewest Severe miles, then fewest High miles,
    then lowest average risk, then shortest time. No Travel miles are worse
    than Severe, so they are compared first."""
    def key(r):
        s = r["summary"]
        return (
            round(s["miles_by_level"]["No Travel"], 1),
            round(s["miles_by_level"]["Severe"], 1),
            round(s["miles_by_level"]["High"], 1),
            round(s["avg_risk"], 3),
            s["duration_s"],
        )
    best = min(routes, key=key)
    return best["id"], key


def _explain(best, others):
    s = best["summary"]
    parts = []
    if s["miles_by_level"]["No Travel"] > 0:
        parts.append("Every option crosses a No Travel zone; this one has the fewest No Travel miles. Consider changing the departure time.")
    for o in others:
        os_ = o["summary"]
        diff = []
        for level in ("No Travel", "Severe", "High"):
            delta = os_["miles_by_level"][level] - s["miles_by_level"][level]
            if delta > 0.5:
                diff.append(f"{delta:.0f} fewer {level} miles")
        if not diff and os_["avg_risk"] - s["avg_risk"] > 0.01:
            diff.append("lower average risk")
        if not diff:
            minutes = (os_["duration_s"] - s["duration_s"]) / 60
            if minutes > 1:
                diff.append(f"{minutes:.0f} min faster with similar risk")
            else:
                diff.append("similar risk and time")
        parts.append(f"vs Route {o['id']}: " + ", ".join(diff))
    return parts


def plan_trip(origin_q, destination_q, departure, load_lb, interval_mi):
    origin = services.geocode(origin_q)
    destination = services.geocode(destination_q)
    raw_routes = services.get_routes(origin, destination)

    routes = []
    all_points = []
    for idx, raw in enumerate(raw_routes):
        cps = sample_checkpoints(raw["points"], raw["seg_seconds"], interval_mi)
        # Straight-line segment sums differ slightly from the router's road
        # distance; scale mileposts so the last checkpoint equals the trip
        # distance shown to the user.
        scale = raw["distance_mi"] / cps[-1]["mile"] if cps[-1]["mile"] else 1.0
        for c in cps:
            c["mile"] *= scale
        routes.append({"raw": raw, "checkpoints": cps, "id": ROUTE_LABELS[idx]})
        all_points.extend((c["lat"], c["lon"]) for c in cps)

    # One weather request covering every checkpoint of every route, from
    # departure until the slowest route arrives.
    longest_s = max(r["raw"]["duration_s"] for r in routes)
    hours = int(longest_s // 3600) + 2
    weather, resolution = services.hourly_weather(all_points, departure, hours)
    start_hour = departure.replace(minute=0, second=0, microsecond=0)

    cursor = 0
    result_routes = []
    for r in routes:
        for cp in r["checkpoints"]:
            series = weather[cursor]
            cursor += 1
            eta = departure + timedelta(seconds=cp["seconds"])
            hour_index = min(int((eta - start_hour).total_seconds() // 3600), len(series) - 1)
            wx = series[hour_index]
            risk = classify(wx["wind"], wx["rain"], wx["snow"], load_lb)
            cp.update({
                "eta": eta.isoformat(),
                "wind_mph": round(wx["wind"], 1),
                "rain_in_hr": round(wx["rain"], 3),
                "snow_in_hr": round(wx["snow"], 3),
                "risk_level": risk.level,
                "risk": risk.name,
                "reasons": risk.reasons,
                "mile": round(cp["mile"], 1),
            })
            del cp["seconds"]
        miles_by_level, avg = _score_route(r["checkpoints"])
        raw = r["raw"]
        worst = max(c["risk_level"] for c in r["checkpoints"])
        result_routes.append({
            "id": r["id"],
            "geometry": [[round(lat, 5), round(lon, 5)] for lat, lon in raw["points"]],
            "checkpoints": r["checkpoints"],
            "summary": {
                "distance_mi": round(raw["distance_mi"], 1),
                "duration_s": round(raw["duration_s"]),
                "arrival": (departure + timedelta(seconds=raw["duration_s"])).isoformat(),
                "miles_by_level": {LEVEL_NAMES[i]: round(m, 1) for i, m in enumerate(miles_by_level)},
                "avg_risk": round(avg, 3),
                "worst": LEVEL_NAMES[worst],
            },
        })

    best_id, key = _recommend(result_routes)
    best = next(r for r in result_routes if r["id"] == best_id)
    others = sorted((r for r in result_routes if r["id"] != best_id), key=key)
    return {
        "origin": origin,
        "destination": destination,
        "departure": departure.isoformat(),
        "load_lb": load_lb,
        "interval_mi": interval_mi,
        "weather_grid_deg": resolution,
        "routes": result_routes,
        "corridor": corridor_bounds(result_routes),
        "recommended": best_id,
        "why": _explain(best, others),
    }


def corridor_bounds(routes):
    """Box around all routes with a margin, as [[south, west], [north, east]]."""
    lats = [p[0] for r in routes for p in r["geometry"]]
    lons = [p[1] for r in routes for p in r["geometry"]]
    pad_lat = max(0.3, (max(lats) - min(lats)) * 0.1)
    pad_lon = max(0.3, (max(lons) - min(lons)) * 0.1)
    return [[round(min(lats) - pad_lat, 3), round(min(lons) - pad_lon, 3)],
            [round(max(lats) + pad_lat, 3), round(max(lons) + pad_lon, 3)]]


def corridor_heatmap(bounds, departure, load_lb):
    """Risk on a grid over the trip corridor for each hour 0..48."""
    (lat0, lon0), (lat1, lon1) = bounds
    n = HEATMAP_GRID
    grid = [
        (lat0 + (lat1 - lat0) * i / (n - 1), lon0 + (lon1 - lon0) * j / (n - 1))
        for i in range(n) for j in range(n)
    ]
    weather, _ = services.hourly_weather(grid, departure, HEATMAP_HOURS)
    start_hour = departure.replace(minute=0, second=0, microsecond=0)
    frames = []
    for h in range(HEATMAP_HOURS):
        cells = []
        for (lat, lon), series in zip(grid, weather):
            if h >= len(series):
                continue
            wx = series[h]
            risk = classify(wx["wind"], wx["rain"], wx["snow"], load_lb)
            cells.append([round(lat, 3), round(lon, 3), risk.level,
                          round(wx["wind"]), round(wx["rain"], 2), round(wx["snow"], 2)])
        frames.append({"hour": h, "time": (start_hour + timedelta(hours=h)).isoformat(), "cells": cells})
    return {
        "bounds": [[lat0, lon0], [lat1, lon1]],
        "step": [(lat1 - lat0) / (n - 1), (lon1 - lon0) / (n - 1)],
        "frames": frames,
    }
