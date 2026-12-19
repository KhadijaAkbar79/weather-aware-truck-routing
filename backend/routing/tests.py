from datetime import datetime, timedelta, timezone
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.test import APIClient

from . import planner, services
from .geo import haversine_mi, sample_checkpoints
from .risk import HIGH, LOW, MODERATE, NO_TRAVEL, SEVERE, classify


class WindThresholdTests(SimpleTestCase):
    def test_bands(self):
        cases = [(0, LOW), (24.9, LOW), (25, MODERATE), (34.9, MODERATE), (35, HIGH),
                 (44.9, HIGH), (45, SEVERE), (54.9, SEVERE), (55, NO_TRAVEL), (80, NO_TRAVEL)]
        for mph, level in cases:
            with self.subTest(mph=mph):
                self.assertEqual(classify(mph, 0, 0, 0).level, level)


class RainThresholdTests(SimpleTestCase):
    def test_bands(self):
        cases = [(0, LOW), (0.09, LOW), (0.10, MODERATE), (0.24, MODERATE), (0.25, HIGH),
                 (0.49, HIGH), (0.50, SEVERE), (1.00, SEVERE), (1.01, NO_TRAVEL)]
        for rain, level in cases:
            with self.subTest(rain=rain):
                self.assertEqual(classify(0, rain, 0, 0).level, level)


class SnowThresholdTests(SimpleTestCase):
    def test_bands(self):
        cases = [(0, LOW), (0.49, LOW), (0.5, MODERATE), (0.99, MODERATE), (1.0, HIGH),
                 (1.99, HIGH), (2.0, SEVERE), (3.0, SEVERE), (3.01, NO_TRAVEL)]
        for snow, level in cases:
            with self.subTest(snow=snow):
                self.assertEqual(classify(0, 0, snow, 0).level, level)


class WorstConditionWinsTests(SimpleTestCase):
    def test_worst_of_three(self):
        risk = classify(26, 0.3, 0.6, 0)  # Moderate wind, High rain, Moderate snow
        self.assertEqual(risk.level, HIGH)
        self.assertIn("rain 0.30 in/hr", risk.reasons)


class LoadRuleTests(SimpleTestCase):
    def test_55_mph_is_no_travel_for_any_load(self):
        self.assertEqual(classify(55, 0, 0, 0).level, NO_TRAVEL)
        self.assertEqual(classify(60, 0, 0, 80_000).level, NO_TRAVEL)

    def test_45_to_54_mph_over_30000_lb_is_no_travel(self):
        self.assertEqual(classify(45, 0, 0, 30_001).level, NO_TRAVEL)
        self.assertEqual(classify(54.9, 0, 0, 45_000).level, NO_TRAVEL)

    def test_45_to_54_mph_light_load_stays_severe(self):
        self.assertEqual(classify(50, 0, 0, 30_000).level, SEVERE)

    def test_35_to_44_mph_over_40000_lb_is_severe(self):
        self.assertEqual(classify(35, 0, 0, 40_001).level, SEVERE)
        self.assertEqual(classify(44.9, 0, 0, 50_000).level, SEVERE)

    def test_35_to_44_mph_light_load_stays_high(self):
        self.assertEqual(classify(40, 0, 0, 40_000).level, HIGH)

    def test_load_rule_never_lowers_risk(self):
        # Heavy rain is No Travel on its own; the wind/load rule must not lower it.
        self.assertEqual(classify(40, 1.5, 0, 45_000).level, NO_TRAVEL)

    def test_below_35_mph_load_does_not_matter(self):
        self.assertEqual(classify(30, 0, 0, 80_000).level, MODERATE)


class CheckpointSamplingTests(SimpleTestCase):
    def _line(self):
        # About 69 miles per degree of latitude: ~138 miles due north.
        points = [(40.0 + i * 0.1, -90.0) for i in range(21)]
        seconds = [600.0] * 20  # 10 minutes per segment, 200 minutes total
        return points, seconds

    def test_spacing_and_endpoints(self):
        points, seconds = self._line()
        total = haversine_mi(points[0], points[-1])
        for interval in (10, 25, 50):
            with self.subTest(interval=interval):
                cps = sample_checkpoints(points, seconds, interval)
                self.assertEqual(cps[0]["mile"], 0)
                self.assertAlmostEqual(cps[-1]["mile"], total, places=3)
                for a, b in zip(cps[1:-2], cps[2:-1]):
                    self.assertAlmostEqual(b["mile"] - a["mile"], interval, places=6)
                self.assertEqual(len(cps), int(total // interval) + 2)

    def test_time_is_interpolated(self):
        points, seconds = self._line()
        cps = sample_checkpoints(points, seconds, 10)
        self.assertAlmostEqual(cps[-1]["seconds"], 12000, places=3)
        times = [c["seconds"] for c in cps]
        self.assertEqual(times, sorted(times))
        # Uniform speed: time fraction equals distance fraction.
        mid = cps[len(cps) // 2]
        self.assertAlmostEqual(mid["seconds"] / 12000, mid["mile"] / cps[-1]["mile"], places=3)


def _route(rid, levels, duration_s, step=10):
    cps = [{"mile": i * step, "risk_level": lv} for i, lv in enumerate(levels)]
    miles, avg = planner._score_route(cps)
    names = ["Low", "Moderate", "High", "Severe", "No Travel"]
    return {"id": rid, "summary": {
        "miles_by_level": {names[i]: m for i, m in enumerate(miles)},
        "avg_risk": avg, "duration_s": duration_s}}


class RecommendationTests(SimpleTestCase):
    def test_segment_gets_worse_end(self):
        miles, avg = planner._score_route([
            {"mile": 0, "risk_level": LOW}, {"mile": 10, "risk_level": SEVERE}, {"mile": 20, "risk_level": LOW}])
        self.assertEqual(miles[SEVERE], 20)
        self.assertEqual(avg, SEVERE)

    def test_fewest_severe_beats_faster(self):
        a = _route("A", [0, 3, 0], 3600)
        b = _route("B", [0, 2, 2, 0], 7200)
        best, _ = planner._recommend([a, b])
        self.assertEqual(best, "B")

    def test_then_fewest_high(self):
        a = _route("A", [0, 2, 0], 3600)
        b = _route("B", [0, 1, 1, 0], 7200)
        self.assertEqual(planner._recommend([a, b])[0], "B")

    def test_then_lowest_average(self):
        a = _route("A", [1, 1, 1], 3600)
        b = _route("B", [0, 0, 1], 7200)
        self.assertEqual(planner._recommend([a, b])[0], "B")

    def test_then_shortest_time(self):
        a = _route("A", [0, 0, 0], 7200)
        b = _route("B", [0, 0, 0], 3600)
        self.assertEqual(planner._recommend([a, b])[0], "B")

    def test_no_travel_is_worse_than_severe(self):
        a = _route("A", [0, 4, 0], 3600)
        b = _route("B", [0, 3, 3, 3, 0], 7200)
        self.assertEqual(planner._recommend([a, b])[0], "B")


def _fake_weather(locations, start, hours):
    # Strong wind (40 mph) west of -89.5, calm elsewhere.
    return [[{"wind": 40.0 if lon < -89.5 else 5.0, "rain": 0.0, "snow": 0.0}] * hours
            for lat, lon in locations], 0.1


class PlanTripTests(SimpleTestCase):
    def setUp(self):
        straight = [(41.0 + i * 0.05, -89.0) for i in range(41)]  # calm, ~138 mi
        west = [(41.0, -89.0), (41.5, -90.0), (42.5, -90.0), (43.0, -89.0)]  # windy, longer
        self.routes = [
            {"points": west, "seg_seconds": [1800.0] * 3, "distance_mi": 190, "duration_s": 5400},
            {"points": straight, "seg_seconds": [180.0] * 40, "distance_mi": 138, "duration_s": 7200},
        ]

    def test_full_plan(self):
        dep = datetime.now(timezone.utc) + timedelta(hours=2)
        with mock.patch.object(services, "geocode", side_effect=[
                {"name": "A", "lat": 41.0, "lon": -89.0}, {"name": "B", "lat": 43.0, "lon": -89.0}]), \
             mock.patch.object(services, "get_routes", return_value=self.routes), \
             mock.patch.object(services, "hourly_weather", side_effect=_fake_weather):
            result = planner.plan_trip("A", "B", dep, 45_000, 25)
        self.assertEqual([r["id"] for r in result["routes"]], ["A", "B"])
        # Route A has 40 mph wind with a 45,000 lb load -> Severe; B is calm.
        self.assertEqual(result["routes"][0]["summary"]["worst"], "Severe")
        self.assertEqual(result["routes"][1]["summary"]["worst"], "Low")
        self.assertEqual(result["recommended"], "B")
        cp = result["routes"][1]["checkpoints"][1]
        for key in ("lat", "lon", "mile", "eta", "wind_mph", "rain_in_hr", "snow_in_hr", "risk", "risk_level"):
            self.assertIn(key, cp)
        self.assertTrue(result["why"])


class ApiValidationTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()
        self.good = {
            "origin": "Chicago, IL", "destination": "St. Louis, MO",
            "departure": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
            "load_lb": 35000, "interval_mi": 25,
        }

    def test_health(self):
        self.assertEqual(self.client.get("/api/health/").json(), {"status": "ok"})

    def test_rejects_missing_fields(self):
        r = self.client.post("/api/plan/", {}, format="json")
        self.assertEqual(r.status_code, 400)
        for field in ("origin", "destination", "departure", "load_lb"):
            self.assertIn(field, r.json())

    def test_rejects_bad_interval_and_negative_load(self):
        r = self.client.post("/api/plan/", {**self.good, "interval_mi": 30, "load_lb": -5}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("interval_mi", r.json())
        self.assertIn("load_lb", r.json())

    def test_rejects_past_and_far_future_departure(self):
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        far = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        for dep in (past, far):
            r = self.client.post("/api/plan/", {**self.good, "departure": dep}, format="json")
            self.assertEqual(r.status_code, 400)

    def test_same_origin_and_destination(self):
        r = self.client.post("/api/plan/", {**self.good, "destination": "chicago, il"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_service_error_is_422(self):
        with mock.patch.object(planner, "plan_trip", side_effect=services.ServiceError("Could not find 'xyz'.")):
            r = self.client.post("/api/plan/", self.good, format="json")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"], "Could not find 'xyz'.")

    def test_heatmap_bounds_validation(self):
        r = self.client.post("/api/heatmap/", {"departure": self.good["departure"], "load_lb": 0,
                                               "south": 42, "west": -90, "north": 41, "east": -88}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_heatmap_frames(self):
        with mock.patch.object(services, "hourly_weather", side_effect=_fake_weather):
            r = self.client.post("/api/heatmap/", {"departure": self.good["departure"], "load_lb": 0,
                                                   "south": 41, "west": -91, "north": 43, "east": -88}, format="json")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(len(data["frames"]), 49)
        self.assertEqual(len(data["frames"][0]["cells"]), 100)


class _FakeResponse:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")


class WeatherServiceTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_nearby_points_share_one_forecast_cell(self):
        calls = []

        def fake_get(url, params, timeout):
            lats = params["latitude"].split(",")
            calls.append(len(lats))
            return _FakeResponse(200, [{"hourly": {"wind_speed_10m": [float(i)] * 3, "rain": [0.0] * 3, "snowfall": [0.0] * 3}}
                                       for i, _ in enumerate(lats)])

        start = datetime(2030, 1, 1, 10, 30, tzinfo=timezone.utc)
        with mock.patch.object(services.HTTP, "get", side_effect=fake_get):
            out, res = services.hourly_weather([(40.01, -90.01), (40.02, -90.02), (41.0, -91.0)], start, 3)
        self.assertEqual(res, 0.1)
        self.assertEqual(calls, [2])            # two unique cells requested once
        self.assertEqual(len(out), 3)           # one series per input point
        self.assertIs(out[0], out[1])           # the two close points share a cell
        self.assertEqual(out[2][0]["wind"], 1.0)

    def test_rate_limit_gives_clear_message(self):
        with mock.patch.object(services.HTTP, "get", return_value=_FakeResponse(429, {})):
            with self.assertRaises(services.ServiceError) as ctx:
                services.hourly_weather([(40.0, -90.0)], datetime(2030, 1, 1, tzinfo=timezone.utc), 2)
        self.assertIn("limit", str(ctx.exception))

    def test_no_road_route(self):
        with mock.patch.object(services.HTTP, "get", return_value=_FakeResponse(400, {"code": "NoRoute", "message": "Impossible route"})):
            with self.assertRaises(services.ServiceError) as ctx:
                services.get_routes({"lat": 21.3, "lon": -157.8}, {"lat": 39.7, "lon": -105.0})
        self.assertIn("No drivable road route", str(ctx.exception))


    def test_grid_gets_coarser_for_very_long_trips(self):
        def fake_get(url, params, timeout):
            n = len(params["latitude"].split(","))
            return _FakeResponse(200, [{"hourly": {"wind_speed_10m": [1.0], "rain": [0.0], "snowfall": [0.0]}}] * n)

        points = [(35.0, -120.0 + i * 0.1) for i in range(300)]  # 300 distinct 0.1-degree cells
        with mock.patch.object(services.HTTP, "get", side_effect=fake_get):
            out, res = services.hourly_weather(points, datetime(2030, 1, 1, tzinfo=timezone.utc), 1, max_cells=100)
        self.assertEqual(len(out), 300)
        self.assertGreater(res, 0.1)
        self.assertLessEqual(len({id(s) for s in out}), 100)
