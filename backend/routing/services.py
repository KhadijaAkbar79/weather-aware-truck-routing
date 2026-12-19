"""Clients for the third-party APIs: geocoding, routing and weather.

All three are free and need no API key:
- Nominatim (OpenStreetMap) for geocoding
- OSRM for routes (with alternatives)
- Open-Meteo for hourly forecasts
Responses are cached so the map, the slider and repeat searches stay fast.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone

import requests
from django.conf import settings
from django.core.cache import cache

from .geo import offset_point

HTTP = requests.Session()
HTTP.headers["User-Agent"] = "weather-aware-truck-routing/1.0 (assessment demo)"
TIMEOUT = 20

# OSRM's public server only has a car profile. Trucks are slower, so ETAs
# are stretched by this factor (documented in the README).
TRUCK_TIME_FACTOR = 1.15


class ServiceError(Exception):
    """A third-party API failed or returned nothing useful."""


def _cached(key_parts, ttl, fn):
    key = "svc:" + hashlib.sha1(json.dumps(key_parts, sort_keys=True, default=str).encode()).hexdigest()
    hit = cache.get(key)
    if hit is not None:
        return hit
    value = fn()
    cache.set(key, value, ttl)
    return value


# --- Geocoding -------------------------------------------------------------

def geocode(query):
    query = query.strip()
    if not query:
        raise ServiceError("Location is empty.")

    def fetch():
        r = HTTP.get(
            settings.NOMINATIM_URL,
            params={"q": query, "format": "json", "limit": 1, "countrycodes": "us,ca"},
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
        if not data:
            raise ServiceError(f"Could not find '{query}'.")
        top = data[0]
        return {"name": top["display_name"], "lat": float(top["lat"]), "lon": float(top["lon"])}

    return _cached(["geo", query.lower()], 60 * 60 * 24 * 7, fetch)


# --- Routing ---------------------------------------------------------------

def _osrm(coords, alternatives):
    path = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in coords)

    def fetch():
        r = HTTP.get(
            f"{settings.OSRM_URL}/route/v1/driving/{path}",
            params={
                "alternatives": "3" if alternatives else "false",
                "overview": "full",
                "geometries": "geojson",
                "annotations": "duration",
            },
            timeout=TIMEOUT,
        )
        if r.status_code == 429:
            raise ServiceError("The routing service is busy. Please wait a minute and try again.")
        try:
            data = r.json()
        except ValueError:
            r.raise_for_status()
            raise
        if data.get("code") == "NoRoute":
            raise ServiceError("No drivable road route connects these two places.")
        if data.get("code") != "Ok":
            r.raise_for_status()
            raise ServiceError(data.get("message") or "No route found.")
        routes = []
        for route in data["routes"]:
            points = [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]
            seg_seconds = []
            for leg in route["legs"]:
                seg_seconds.extend(d * TRUCK_TIME_FACTOR for d in leg["annotation"]["duration"])
            routes.append({
                "points": points,
                "seg_seconds": seg_seconds,
                "distance_mi": route["distance"] / 1609.344,
                "duration_s": route["duration"] * TRUCK_TIME_FACTOR,
            })
        return routes

    return _cached(["osrm", path, alternatives], 60 * 60 * 6, fetch)


def _is_distinct(candidate, existing):
    """Reject a route that is almost the same length as one we already have."""
    for r in existing:
        if abs(candidate["distance_mi"] - r["distance_mi"]) < 0.02 * r["distance_mi"]:
            return False
    return True


def get_routes(origin, destination, wanted=3):
    a = (origin["lat"], origin["lon"])
    b = (destination["lat"], destination["lon"])
    routes = _osrm([a, b], alternatives=True)[:wanted]
    if not routes:
        raise ServiceError("No route found between these places.")

    # OSRM often returns fewer than three alternatives. Force extra options
    # through a detour point on either side of the straight line.
    direct_mi = routes[0]["distance_mi"]
    for side in (1, -1, 2, -2):
        if len(routes) >= wanted:
            break
        via = offset_point(a, b, 0.5, side * max(25.0, direct_mi * 0.12))
        try:
            candidate = _osrm([a, via, b], alternatives=False)[0]
        except (ServiceError, requests.RequestException):
            continue
        # Skip detours that are absurdly long compared with the fastest route.
        if candidate["distance_mi"] < direct_mi * 1.6 and _is_distinct(candidate, routes):
            routes.append(candidate)
    return routes


# --- Weather ---------------------------------------------------------------

def _hour_floor(dt):
    return dt.replace(minute=0, second=0, microsecond=0)


def hourly_weather(locations, start, hours, max_cells=450):
    """Hourly wind (mph), rain (in/hr) and snowfall (in/hr) for many points.

    locations: list of (lat, lon). start: aware UTC datetime.
    Returns (series, resolution): one list per location of
    [{"wind": .., "rain": .., "snow": ..}] * hours, where index 0 is the hour
    containing `start`, and the grid size in degrees that was used.
    """
    start = _hour_floor(start.astimezone(timezone.utc))
    end = start + timedelta(hours=hours - 1)
    # Forecast models have a grid of roughly 3-11 km, so points closer than
    # ~0.1 degree share a forecast cell. Round to that grid and ask once per
    # unique cell. For very long trips the grid is made coarser, step by
    # step, until the request fits the free API's per-minute limit.
    resolution = 0.1
    while True:
        rounded = [(round(lat / resolution) * resolution, round(lon / resolution) * resolution)
                   for lat, lon in locations]
        rounded = [(round(a, 3), round(b, 3)) for a, b in rounded]
        unique = list(dict.fromkeys(rounded))
        if len(unique) <= max_cells or resolution >= 0.5:
            break
        resolution = round(resolution + 0.05, 2)
    by_cell = {}
    for i in range(0, len(unique), 100):
        chunk = unique[i:i + 100]

        def fetch(chunk=chunk):
            r = HTTP.get(
                settings.OPEN_METEO_URL,
                params={
                    "latitude": ",".join(str(p[0]) for p in chunk),
                    "longitude": ",".join(str(p[1]) for p in chunk),
                    "hourly": "wind_speed_10m,rain,snowfall",
                    "wind_speed_unit": "mph",
                    "precipitation_unit": "inch",
                    "timezone": "GMT",
                    "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
                    "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
                },
                timeout=TIMEOUT,
            )
            if r.status_code == 400:
                raise ServiceError(r.json().get("reason", "Weather request rejected."))
            if r.status_code == 429:
                raise ServiceError(
                    "The free weather service limit was reached. Wait a minute, or use a "
                    "25 or 50 mile checkpoint spacing for very long trips.")
            r.raise_for_status()
            data = r.json()
            if isinstance(data, dict):
                data = [data]
            result = []
            for item in data:
                h = item["hourly"]
                result.append([
                    {"wind": w or 0.0, "rain": rn or 0.0, "snow": s or 0.0}
                    for w, rn, s in zip(h["wind_speed_10m"], h["rain"], h["snowfall"])
                ])
            return result

        series = _cached(["wx", chunk, start.isoformat(), hours], 60 * 30, fetch)
        by_cell.update(zip(chunk, series))
    return [by_cell[c] for c in rounded], resolution


def max_forecast_start():
    """Open-Meteo forecasts reach 16 days; keep a safe margin."""
    return datetime.now(timezone.utc) + timedelta(days=14)
