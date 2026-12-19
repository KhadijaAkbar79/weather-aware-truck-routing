"""Geometry helpers: distances along a route and checkpoint sampling."""
import math

EARTH_RADIUS_MI = 3958.8
METERS_PER_MILE = 1609.344


def haversine_mi(a, b):
    """Distance in miles between two (lat, lon) points."""
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(h))


def sample_checkpoints(points, seg_seconds, interval_mi):
    """Walk the route and drop a checkpoint every `interval_mi` miles.

    points: list of (lat, lon) along the route.
    seg_seconds: travel time of each segment (len(points) - 1 values).
    Returns dicts with lat, lon, mile and seconds from departure. The start
    and the destination are always included.
    """
    if len(points) < 2:
        raise ValueError("route needs at least two points")
    checkpoints = [{"lat": points[0][0], "lon": points[0][1], "mile": 0.0, "seconds": 0.0}]
    travelled_mi = 0.0
    travelled_s = 0.0
    next_mark = interval_mi
    for i in range(len(points) - 1):
        a, b = points[i], points[i + 1]
        seg_mi = haversine_mi(a, b)
        seg_s = seg_seconds[i]
        while seg_mi > 0 and travelled_mi + seg_mi >= next_mark:
            f = (next_mark - travelled_mi) / seg_mi
            checkpoints.append({
                "lat": a[0] + (b[0] - a[0]) * f,
                "lon": a[1] + (b[1] - a[1]) * f,
                "mile": next_mark,
                "seconds": travelled_s + seg_s * f,
            })
            next_mark += interval_mi
        travelled_mi += seg_mi
        travelled_s += seg_s
    end = points[-1]
    if travelled_mi - checkpoints[-1]["mile"] > 0.5:
        checkpoints.append({"lat": end[0], "lon": end[1], "mile": travelled_mi, "seconds": travelled_s})
    return checkpoints


def offset_point(a, b, fraction, side_mi):
    """Point at `fraction` along a->b, pushed `side_mi` miles to the side.

    Used to force a different third route when the router returns fewer
    than three alternatives.
    """
    lat = a[0] + (b[0] - a[0]) * fraction
    lon = a[1] + (b[1] - a[1]) * fraction
    # Perpendicular direction in a local flat approximation.
    dx = (b[1] - a[1]) * math.cos(math.radians(lat))
    dy = b[0] - a[0]
    length = math.hypot(dx, dy) or 1.0
    px, py = -dy / length, dx / length
    deg = side_mi / 69.0
    return (lat + py * deg, lon + px * deg / max(math.cos(math.radians(lat)), 0.2))
