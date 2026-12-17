# Weather-Aware Truck Routing: Project Plan

## Goal
A React + Django web app that helps a truck driver pick the safest route from 3 options, based on weather, load weight and travel time.

**Inputs:** origin, destination, departure date/time, load weight (lb)
**Deliverables:** GitHub repo, hosted app, 5-10 min Loom walkthrough
**Grading:** 40% routing/weather/risk/recommendation logic, 40% UI/map/heatmap smoothness and performance, 15% code quality, 5% docs and walkthrough

## Tech Stack

| Area | Choice | Notes |
|---|---|---|
| Frontend | React (Vite) | SPA |
| Map | Mapbox GL JS | Routes, checkpoints, heatmap layer |
| Geocoding | Mapbox Geocoding API | Address autocomplete |
| Routing | OpenRouteService `driving-hgv` (OSM, truck-aware) | Behind a provider interface. Fallback: HERE Routing v8 (`transportMode=truck`) |
| Weather | Open-Meteo | Free, no key, batched multi-point hourly forecast, mph/inch units |
| Backend | Django + Django REST Framework | Risk engine, checkpoints, ETAs, recommendation |
| Tests | pytest (backend), Vitest (frontend) | Risk engine boundary tests are the priority |
| Hosting | Vercel (frontend + Django serverless) | Fallback for backend: Render or Fly.io. Frontend alternative: Cloudflare Pages |
| Dev | Local machine, no AWS | |
| Repo | GitHub `prajyotmane01/spotter-assignment` (public) | |

## Architecture
1. Frontend sends origin, destination, departure time and load weight to `POST /api/routes/analyze`.
2. Backend geocodes if needed and requests up to 3 truck routes from the routing provider.
3. For each route, place checkpoints every N miles (10 / 25 / 50, configurable) and compute each checkpoint's ETA.
4. Fetch Open-Meteo hourly forecasts in batched requests and pick the hour matching each ETA.
5. Classify wind, rain and snow per checkpoint, apply load overrides, and take the worst level.
6. Each checkpoint represents a segment, so risk miles are summed per level.
7. Rank routes and return routes, checkpoints, risk levels, ETAs, summaries and the recommended route.
8. Frontend renders them on Mapbox. A separate corridor forecast endpoint feeds the heatmap and 0-48h slider.

## Risk Rules
| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25-34 | 35-44 | 45-54 | >=55 |
| Rain (in/hr) | <0.10 | 0.10-0.25 | 0.25-0.50 | 0.50-1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5-1.0 | 1.0-2.0 | 2.0-3.0 | >3.0 |

Load overrides:
- Wind >=55 mph: No Travel for any load
- Wind 45-54 mph and load >30,000 lb: No Travel
- Wind 35-44 mph and load >40,000 lb: Severe

Checkpoint risk = worst of wind, rain and snow after overrides.

## Recommendation Order
1. Fewest Severe miles
2. Fewest High miles
3. Lowest average risk
4. Shortest travel time

## Milestones
1. Scaffold backend and frontend, create the repo. Done when `PLAN.md` is committed.
2. Risk engine with boundary tests.
3. Routing provider interface, ORS integration, and an early test of the alternatives limit on long trips.
4. Checkpoint sampling and ETAs.
5. Open-Meteo integration, ETA-aligned.
6. Recommendation ranking.
7. React form and Mapbox map: routes, checkpoints, summaries.
8. Heatmap and 0-48h slider, performance tuning.
9. README, deploy, Loom script and recording.

## Known Risks and Decisions
- ORS public API limits alternatives on long trips (about 100 km). Test early and switch to HERE if it blocks the 3-route requirement.
- Mapbox Directions has no truck profile, so it is not used for routing.
- Vercel serverless timeouts: batch and parallelize weather calls. Move the backend to Render or Fly.io if needed.
- Gross vehicle weight for routing restrictions assumes a tractor-trailer tare added to the entered load weight (configurable). Weather risk rules use the entered load weight only.
- Forecast limit: handle trips that extend past the forecast window.
- Unit handling: request mph and inch from Open-Meteo. Snowfall is converted from cm/hr.

## Needed From Owner
- Mapbox public token
- OpenRouteService API key (HERE key only if we switch)
- Vercel account, and GitHub access for deploys
- Loom recording
