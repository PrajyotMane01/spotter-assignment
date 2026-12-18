# Spotter: Weather-Aware Truck Routing

**Live app:** https://spotter-app-ruddy.vercel.app (API: https://spotter-api-red.vercel.app)

A driver enters an origin, destination, departure time and load weight. The app gets 3 truck routes, checks the weather along each one at the time the truck will actually be there, rates the risk, and recommends the safest route. A map shows the routes, checkpoints and a weather ribbon you can scrub 0 to 48 hours ahead.

Built with React + Django. About 5 hours of work end to end. See [PLAN.md](PLAN.md) for the full design notes, sources and decisions.

## How it works

1. **Routes.** HERE Routing v8 (`transportMode=truck`) returns 3 truck routes. The load weight, plus a 35,000 lb tractor-trailer tare, is sent as gross weight so weight-restricted roads are avoided.
2. **Checkpoints and ETAs.** Each route gets checkpoints at the start, every N miles (10, 25 or 50) and the end. ETAs assume constant speed along the route.
3. **Weather.** Open-Meteo gives hourly wind, rain and snow. Each checkpoint uses the forecast hour nearest its own ETA, not the departure time.
4. **Risk.** Each checkpoint is rated Low, Moderate, High, Severe or No Travel from the table below, then the load rules are applied. The checkpoint's risk is the worst of wind, rain and snow.
5. **Recommendation.** Routes are ranked by fewest No Travel miles, then fewest Severe miles, then fewest High miles, then lowest average risk, then shortest time.
6. **Map.** Routes, checkpoints and ETAs are drawn on Mapbox. The selected route shows a weather ribbon, and the slider shows the weather if you leave up to 48 hours later (it only recolors the ribbon, no refetching).

### Risk rules

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25-34 | 35-44 | 45-54 | 55+ |
| Rain (in/hr) | <0.10 | 0.10-0.25 | 0.25-0.50 | 0.50-1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5-1.0 | 1.0-2.0 | 2.0-3.0 | >3.0 |

Load overrides: wind 55+ mph is No Travel for any load. Wind 45-54 mph with a load over 30,000 lb is No Travel. Wind 35-44 mph with a load over 40,000 lb is Severe.

### Assumptions

- **Shared edge values** (rain 0.25, snow 1.0) go to the higher level, the cautious choice. "Greater than" limits (rain 1.00, snow 3.0, loads of 30,000 and 40,000 lb) do not trigger at the limit itself. Both are covered by boundary tests.
- **Wind** uses sustained speed. Gusts are shown in checkpoint popups but do not drive risk.
- **No Travel is ranked first.** The brief orders by Severe miles first. A route with impassable stretches should never beat one without, so No Travel miles come before it.
- **Risk miles** are real distances: each checkpoint stands for the stretch halfway to its neighbours.
- **Forecast range.** Open-Meteo covers about 15 days ahead. Trips outside it return a clear error instead of guessed weather.
- The app is a decision aid. Federal rules set no numeric weather limits for trucks, and the driver makes the final call. Sources for the thresholds are listed in [PLAN.md](PLAN.md).

## Extra features

- **Simulate a storm.** A demo toggle swaps real weather for a deterministic storm cell, so you can see High and Severe stretches even on a calm day. Flipping it re-runs the last trip.
- **Forecast look.** Smudge (default) or Clouds for the weather ribbon.
- **Place autocomplete** with pins on the map as soon as you pick a place.
- **Route insights card** with the worst stretch, peak wind, gust, rain and snow, and a risk-along-the-route line.

## Project layout

```
backend/    Django API (plain JSON views, no DRF)
  api/risk.py        thresholds, load overrides, risk score
  api/geo.py         checkpoints, ETAs, line simplification
  api/weather.py     Open-Meteo client with a 30 minute cache
  api/recommend.py   route ranking
  api/simulation.py  the demo storm
  api/routing/       HERE routing and geocoding
  api/views.py       endpoints
  api/tests/         133 tests
frontend/   React 19 + Vite + Tailwind + Mapbox GL JS
  src/components/    sidebar, map, forecast slider, insights card
```

### API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/routes` | Routes, checkpoints, risk, ETAs and the recommendation |
| POST | `/api/heatmap` | Weather scores for the 0 to 48 hour slider |
| GET | `/api/places?q=` | Place suggestions (3+ characters) |
| GET | `/api/health` | Health check |

`POST /api/routes` takes `origin`, `destination` (typed text, or a picked place `{label, lng, lat}`), `departure` (ISO time), `load_lb`, optional `interval` (10, 25 or 50) and optional `simulate`.

## Run locally

You need Python 3.10+, Node 20+, a [HERE API key](https://platform.here.com) and a [Mapbox public token](https://account.mapbox.com). Open-Meteo needs no key.

**Backend**

```bash
cd backend
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env        # then set HERE_API_KEY
./venv/bin/python manage.py runserver 8000
```

**Frontend**

```bash
cd frontend
npm install
cp .env.example .env.development   # then set VITE_MAPBOX_TOKEN
npm run dev
```

Open http://localhost:5173.

### Environment variables

| File | Variable | Purpose |
|---|---|---|
| `backend/.env` | `HERE_API_KEY` | Truck routing and geocoding |
| `backend/.env` | `CORS_ALLOWED_ORIGINS` | Comma-separated frontend origins allowed to call the API |
| `frontend/.env.development` | `VITE_API_URL` | Backend address (`http://localhost:8000` locally) |
| `frontend/.env.development` | `VITE_MAPBOX_TOKEN` | Mapbox public token |

Env files are gitignored. Only the `.env.example` files are committed.

### Tests and checks

```bash
cd backend && ./venv/bin/python manage.py test    # 133 tests
cd frontend && npm run lint && npm run build
```

## Deploy (Vercel)

Create two Vercel projects from this repo.

| Project | Root directory | Environment variables |
|---|---|---|
| Backend | `backend` | `HERE_API_KEY`, `DJANGO_SECRET_KEY` (long random string), `DJANGO_DEBUG=false`, `ALLOWED_HOSTS=.vercel.app`, `CORS_ALLOWED_ORIGINS` (the frontend URL) |
| Frontend | `frontend` | `VITE_API_URL` (the backend URL), `VITE_MAPBOX_TOKEN` |

Deploy the backend first and note its URL, then the frontend, then set `CORS_ALLOWED_ORIGINS` on the backend and redeploy it. The forecast cache lives in memory, so on serverless it is often empty and each search may call Open-Meteo fresh.

## Known limitations

- ETAs assume constant speed.
- Each new trip needs about 400 weather lookups against Open-Meteo's free tier. Forecasts are cached for 30 minutes per place, but the cache is per process, so it helps less on serverless hosting.
- Long trips return a few hundred KB of route lines, and the Mapbox bundle is over 500 KB.
- US places only.
