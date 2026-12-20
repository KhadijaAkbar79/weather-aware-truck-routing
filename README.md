# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver choose the safest route. It weighs the weather the truck will actually meet, the load weight and the travel time.

The user enters an origin, a destination, a departure date/time and a load weight. The app then:

1. Builds **3 route options** with a routing API.
2. Samples the weather every **10, 25 or 50 miles** (user's choice). Each checkpoint uses the forecast for the hour the truck is **expected to arrive there**, not the weather at departure.
3. Classifies the risk at each checkpoint with the given rules for **wind, rain, snow and load**.
4. **Recommends** the best route: fewest Severe miles, then fewest High miles, then lowest average risk, then shortest time.
5. Shows all routes, checkpoints, risk levels, ETAs and route summaries on a **map**.
6. Shows a **weather heatmap** over the trip corridor, with a **0–48 hour forecast slider**.

## Live demo, code and walkthrough

- Hosted app: https://weather-aware-truck-routing-three-gules.vercel.app
- Code: https://github.com/KhadijaAkbar79/weather-aware-truck-routing
- Loom walkthrough: _add link_

## Tech stack

| Part | Choice | Why |
|---|---|---|
| Frontend | React 19 + Vite, Leaflet (react-leaflet) | Light, fast map rendering |
| Backend | Django 5 + Django REST Framework | Required stack; stateless JSON API |
| Geocoding | Nominatim (OpenStreetMap) | Free, no key |
| Routing | OSRM | Free, returns route alternatives and per-segment durations |
| Weather | Open-Meteo hourly forecast | Free, no key, up to 16 days, many points per request |

No API keys are needed to run it.

## How it works

### Routes
OSRM is asked for alternatives. When it returns fewer than three, extra options are made by routing through a detour point to the left and to the right of the straight line. A detour is skipped if it is more than 60% longer than the fastest route or almost the same as an existing one.

OSRM's public server only has a car profile, so all durations are multiplied by **1.15** (`TRUCK_TIME_FACTOR`) to approximate truck speeds.

### Checkpoints and ETAs
The route line is walked with haversine distance, and a checkpoint is placed every N miles. The start and the destination are always included. The ETA at each checkpoint is the departure time plus the travel time of the road segments up to that point, interpolated inside a segment. Mileposts are scaled so the last checkpoint equals the router's road distance.

### Weather
One Open-Meteo request (in chunks of 100 points) covers every checkpoint of every route, from the departure hour to the latest arrival. Each checkpoint reads the hour that contains its ETA. Points closer than ~0.1° (about the forecast model's grid size) share one forecast cell. The three routes often share stretches of road, so this also removes duplicate requests. The free tier allows about 600 locations per minute. If a very long trip would need more than 450 cells, the grid is made coarser in 0.05° steps (up to 0.5°). Every checkpoint and its ETA is still kept, and the UI shows the grid size used. For example, New York to Los Angeles at 10-mile spacing needs 831 cells at 0.1°.

Units: wind in mph (10 m), rain and snowfall in inches per hour.

### Risk rules

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25–34 | 35–44 | 45–54 | ≥55 |
| Rain (in/hr) | <0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

- A checkpoint's level is the **worst** of wind, rain and snow.
- Boundary values go to the higher band (for example, 25 mph is Moderate and 0.25 in/hr rain is High). The top of the Severe band stays Severe (1.00 in/hr rain), because the brief says "> 1.00" for No Travel.

Load rules, applied on top (they can only raise the level, never lower it):

- ≥55 mph → No Travel for any load
- 45–54 mph and load > 30,000 lb → No Travel
- 35–44 mph and load > 40,000 lb → Severe

### Route scoring and recommendation
Each stretch between two checkpoints gets the **worse** of its two ends, so a storm at either end is never ignored. For each route the app sums the miles at each level and the distance-weighted average risk (Low = 0 … No Travel = 4).

Routes are ranked by:
1. Fewest Severe miles
2. Fewest High miles
3. Lowest average risk
4. Shortest travel time

No Travel is worse than Severe, so No Travel miles are compared before step 1. If every route has No Travel miles, the app warns the driver to consider another departure time. The UI explains why the recommended route won against each other route.

### Heatmap and slider
The backend returns a 10 × 10 grid over the corridor (all routes plus a margin), with the load-adjusted risk level for each hour 0–48 after departure. The frontend turns each hour into a tiny image once, and the browser scales it up with smoothing, which gives a soft heatmap. Moving the slider only swaps the image. The routes and checkpoints are memoised, so they are not redrawn (all 49 frames swept in ~0.2 s in testing).

## API

`POST /api/plan/`
```json
{ "origin": "Denver, CO", "destination": "Salt Lake City, UT",
  "departure": "2026-12-20T15:00:00Z", "load_lb": 42000, "interval_mi": 25 }
```
Returns the geocoded places, the routes (geometry, checkpoints with ETA, weather and risk, and a summary), the corridor box, the recommended route id and the reasons for the recommendation.

`POST /api/heatmap/`: `{ departure, load_lb, south, west, north, east }` → 49 hourly frames of grid cells `[lat, lon, level, wind, rain, snow]`.

`GET /api/health/`

Validation:
- Departure must be between now and 14 days ahead (forecast range).
- Load must be 0–200,000 lb.
- The interval must be 10, 25 or 50.
- Origin and destination must differ.

Errors from the outside APIs come back as clear messages: place not found, no drivable route, or rate limit reached.

## Run locally

Backend (Python 3.11+):
```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
python manage.py test routing # 32 tests
python manage.py runserver
```

Frontend (Node 20+):
```bash
cd frontend
npm install
npm run dev                   # proxies /api to http://127.0.0.1:8000
```

### Environment variables
| Name | Where | Default |
|---|---|---|
| `DJANGO_SECRET_KEY` | backend | dev key (set in production) |
| `DJANGO_DEBUG` | backend | `1` |
| `DJANGO_ALLOWED_HOSTS` | backend | `localhost,127.0.0.1` |
| `CORS_ALLOWED_ORIGINS` | backend | `http://localhost:5173` |
| `VITE_API_URL` | frontend build | empty (same origin / dev proxy) |

### Production (one container)
The `Dockerfile` builds the React app, then runs Django with gunicorn. WhiteNoise serves the built UI from the site root and the API stays under `/api/`, so the hosted app is one URL with no CORS setup.
```bash
docker build -t truck-routing .
docker run -p 8000:8000 -e DJANGO_SECRET_KEY=change-me -e DJANGO_ALLOWED_HOSTS=localhost truck-routing
```
The hosted demo runs on Vercel: `vercel.json` builds the React app as static files and runs the Django API as a Python function (`api/index.py`) under `/api/`.

On Render, `render.yaml` sets everything up (free plan; the public hostname and `PORT` are picked up automatically). On other hosts set `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`.

## Tests
`backend/routing/tests.py` covers:
- every risk threshold, including exact boundary values
- all three load rules, and that they never lower a level
- checkpoint spacing for 10/25/50 miles, and ETA interpolation
- each step of the recommendation order, and No Travel vs Severe
- a full plan with mocked services
- API validation and error responses
- weather de-duplication, and rate-limit and no-route errors

## Limitations and next steps
- OSRM's public server is a demo service and has no truck profile (no bridge heights, weight limits or truck speeds). A production build would use a truck-aware router (GraphHopper truck, HERE, PC*MILER).
- The free Open-Meteo tier limits requests per minute. Very long trips use a coarser weather grid. Many searches in the same minute can still hit the limit, and the app then asks the user to wait a minute.
- Forecasts are hourly, so a checkpoint uses the forecast for the hour that contains its ETA.
- The in-memory cache resets on restart; Redis would be used in production.
