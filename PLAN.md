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
| Routing | HERE Routing v8 (`transportMode=truck`) | Behind a provider interface. Chosen after testing OpenRouteService (see below) |
| Weather | Open-Meteo | Free, no key, batched multi-point hourly forecast, mph/inch units |
| Backend | Django + Django REST Framework | Risk engine, checkpoints, ETAs, recommendation |
| Tests | Django test runner (backend), Vitest (frontend) | Risk engine boundary tests are the priority |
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
8. Frontend renders them on Mapbox. A separate heatmap endpoint feeds the heatmap and the slider, which means "weather if you leave N hours later".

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

### Boundary convention
The brief's ranges share edge values (rain 0.25, snow 1.0). A shared edge goes to the higher level (conservative). Where the brief says strictly "greater than" for No Travel (rain 1.00, snow 3.0, loads of 30,000 / 40,000 lb), the limit itself does not trigger it. These choices are covered by boundary tests in `backend/api/tests/test_risk.py`.

## Sources and Rationale

The thresholds and load rules come from the assessment brief and are implemented as given. The sources below were checked to see whether the brief's numbers are reasonable, and where they differ. They are living reference pages (current text of regulations and agency pages); we could not confirm a 2026 publication date for each, so each entry notes what it is.

| Topic | Source | What it says | How it relates to our rules |
|---|---|---|---|
| Wind | [NWS High Wind Warning criteria (glossary)](https://forecast.weather.gov/glossary.php?word=high+wind+warning), [NWS CTP criteria page](https://www.weather.gov/ctp/wwacriteria) | High Wind Warning: sustained 40+ mph for 1+ hour, or gusts 58+ mph | Our High band (35-44 mph) brackets the 40 mph warning level. Our No Travel at 55 mph is just under the 58 mph gust criterion, so it is the more cautious choice. |
| Wind and trucks | [FHWA High Winds](https://ops.fhwa.dot.gov/weather/weather_events/high_winds.htm), [FHWA road weather impacts](https://ops.fhwa.dot.gov/weather/roadimpact.htm) | Wind affects stability of tall vehicles, and roads are closed to large trucks in high winds | Supports the load-based wind overrides. FHWA publishes no national truck wind limit. |
| Wind restriction example | [FHWA review of state practices (2002)](https://ops.fhwa.dot.gov/weather/resources/publications/fhwa/ite2002_currentprac.pdf) | Montana I-90: advisory at 20 mph, high-profile vehicle restriction above 39 mph | Old and state-specific, but in the same range as our Moderate (25) and High (35) starts. |
| Rain | [NWS ASOS present weather sensor](https://www.weather.gov/asos/PresentWeatherSensor.html), [NOAA weather glossary](https://www.noaa.gov/jetstream/appendix/weather-glossary-r) | Light up to 0.10 in/hr, moderate 0.11-0.30, heavy above 0.30 | Our Low/Moderate edge at 0.10 matches. Our scale is finer: High starts at 0.25 and Severe at 0.50, so NWS "heavy" (>0.30) spans our High and Severe. |
| Snow | [NOAA Jetstream snow glossary](https://www.noaa.gov/jetstream/appendix/weather-glossary-s), [NWS snow spotter guidance](https://www.weather.gov/media/ffc/snow_measurement_guidelines.pdf), [NOAA snow intensity study (historical)](https://repository.library.noaa.gov/view/noaa/30378/noaa_30378_DS1.pdf) | NWS has no official in/hr snow categories. Intensity is by visibility, and field guidance treats about 1 in/hr as heavy. A historical study puts heavy above about 2.8 in/hr | Our High at 1.0 in/hr and Severe at 2.0-3.0 in/hr are consistent with these, though not taken from an official in/hr standard. |
| Driver duty | [49 CFR 392.14, eCFR](https://www.ecfr.gov/current/title-49/subtitle-B/chapter-III/subchapter-B/part-392/subpart-B/section-392.14), [FMCSA 392.14](https://www.fmcsa.dot.gov/regulations/title49/section/392.14) | Extreme caution and reduced speed in hazardous conditions. Operation must stop if conditions become sufficiently dangerous. The driver decides. | There is no federal numeric limit, so thresholds are tool guidance. The app informs the driver and does not replace that judgment. |
| Weather data | [Open-Meteo API docs](https://open-meteo.com/en/docs) | `wind_speed_unit=mph` and `precipitation_unit=inch` are supported. Snowfall is returned in cm (or inch), and the docs give a 1:7 water-to-snow conversion | We request mph and inch directly. Snow variable availability on the main forecast endpoint must be confirmed before relying on it. |

Notes:
- Federal regulations set no numeric wind, rain or snow limits for trucks. The brief's thresholds are an operational risk model, and the sources support their general scale rather than each exact number.
- NWS wind criteria are for sustained wind and gusts. Which wind value we pass to the engine (sustained or gust) is decided when weather is integrated.

## Recommendation Order
1. Fewest Severe miles
2. Fewest High miles
3. Lowest average risk
4. Shortest travel time

### Backend assumptions
- **No Travel first.** The brief ranks by Severe miles, High miles, average risk, then time. We rank by No Travel miles before all of these, so a route with impassable stretches never beats one without, even if it has fewer Severe miles.
- **Average risk** is weighted by miles, using levels 0 (Low) to 4 (No Travel).
- **Segments.** Each checkpoint stands for the stretch of road halfway to its neighbours, so segment miles tile the route and "Severe miles" is a real distance.
- **Wind basis.** Risk uses sustained 10 m wind (`wind_speed_10m`). Gusts are returned and shown in the checkpoint popup but are not used for risk, since the brief's thresholds read as sustained speeds and NWS warning criteria treat gusts separately. Switching is a one-line change in `api/weather.py`.
- **Rain** is Open-Meteo `rain + showers`; **snow** is `snowfall` in inches per hour (confirmed available on the main forecast endpoint). Requests use `wind_speed_unit=mph` and `precipitation_unit=inch`. Hourly values are totals for the preceding hour, so they are used directly as in/hr.
- **Forecast matching.** Each checkpoint uses the forecast hour nearest to its ETA (UTC). Open-Meteo serves about 15 days ahead; trips outside that window return a clear error instead of guessed weather.
- **Segments.** The response splits each route into risk-colored segments (one per checkpoint) so the map can color the line itself.
- **Heatmap.** `/api/routes` returns a `corridor` for each route: points along that route, every 10 miles (25 or 50 for very long routes, to keep a route to about 120 points). Each corridor point is `[lng, lat, eta_offset_s]`: where it is and how many seconds after departure the truck reaches it. `POST /api/heatmap` takes those points and returns a score from 0 to 4 for each point and each possible departure, 0 to 48 hours after the planned one. **Each point is read at the time the truck would actually be there** (departure + slider hours + that point's ETA), so a place 2 hours down the road shows the weather 2 hours later, not the weather at departure. The score is a continuous version of the risk level: it equals the level exactly at each threshold (for example 25 mph is 1.0, 35 mph is 2.0) and rises smoothly inside a band, so calm days still show variation. The frontend loads it after the routes and keeps all 49 hours of scores in memory. The slider only rebuilds the ribbon gradient, with no refetching.
- **Heatmap display (corridor ribbon).** The forecast is drawn as a ribbon: the selected route becomes one smooth line, with soft weather clouds around it, whose color follows the weather along the road (Mapbox `line-gradient`, one color stop per corridor sample point). Each stop uses the color of that point's risk level (the floor of its 0 to 4 score), so the ribbon matches the route cards and legend, and colors only blend where the level changes. The clouds are about 7 blurred circles per forecast point, scattered along and across the road with random sizes (fixed seed, so they look the same every time), sized in real meters so they keep their ground size as you zoom, and colored and made more opaque by the forecast score at the slider hour (calm weather is faint, storms are dense). Blurred circles are used because a blurred line with a gradient drew jagged hairs. The colors are exact, not a density estimate like the earlier blurred-blob heatmap, which looked patchy and hid storms. Only the selected route shows it; the other routes stay plain dashed grey lines, and clicking a route card switches the ribbon (no new request). The slider only swaps the gradient colors. Exact levels are still on the route line and the checkpoint popups.
- **Checkpoints** are hidden by default and shown for the selected route with the "Checkpoints" toggle. Clicking one opens a popup with its ETA, wind, rain, snow and risk level.
- **Open-Meteo quota.** The free tier has an hourly request limit (hit during testing: "Hourly API request limit exceeded"), and one trip needs about 400 location lookups (checkpoints plus heatmap points for every route). Forecasts are therefore cached per place and day for 30 minutes, so repeating a trip or nudging the departure costs nothing, and a rate-limit error is shown as a plain "weather service is busy, try again in a few minutes". The cache is in memory per process (`MAX_ENTRIES` raised from Django's default of 300 to 10,000, since a long trip needs about 1,200 entries), so on serverless hosting it only helps while an instance stays warm. Options if limits still bite: a larger heatmap spacing (25 miles), a shared cache such as Redis, or a paid Open-Meteo plan (the free tier is non-commercial).
- **Simulated storm (demo).** Real weather is often calm, so the trip form has a "Simulate a storm (demo)" checkbox. It sends `simulate: true` to `/api/routes` and `/api/heatmap`, and the backend uses `api/simulation.py` instead of Open-Meteo: one deterministic storm cell east of the middle of the requested area, drifting east, strongest about 10 hours after departure and gone by about 30 hours. Checkpoints, risk colors, ranking and the heatmap all use it through the same risk engine, so they agree, and it needs no network or API quota. Routes are hit differently, so the recommendation changes, and leaving later is calmer. The response has `simulated: true` and the sidebar says it is demo weather, not a forecast.
- **Route insights card (top right).** A glass card, the same width as the legend, for the selected route (before a search it just says to search a trip). It ends with the two switches, Simulate a storm and Checkpoints: a worst-stretch callout (mile, ETA, wind, rain and snow at the most severe checkpoint, with its risk level), four peak stats (wind, gust, rain rate, snow rate) and a thin risk-along-the-route line that follows the forecast slider. The callout and stats use the planned departure; the line uses the slider hour.
- **Trip form.** After a successful search the form folds into a one-line trip summary (origin to destination, date, time, load, a "Simulated" tag when on) with an Edit button, so the route cards get the space. Edit expands the form again with the entered values kept; a failed search leaves it open. A swap button between origin and destination reverses the trip.
- **Live simulation switch.** The "Simulate a storm" toggle lives at the bottom of the weather card (top right), next to the Checkpoints toggle, and works before and after a search. Flipping it re-runs the last search with the other weather source (one extra `/api/routes` plus `/api/heatmap`, about 1 to 3 seconds), so the routes, ranking, ribbon and card update without pressing Find route. It has to re-request because the storm changes every risk level and the ranking, not just the colors.
- **Place autocomplete and pins.** The origin and destination boxes suggest US places as you type (3+ characters, 300 ms debounce, stale requests aborted, arrow keys and Enter work). `GET /api/places?q=` returns up to 5 matches from HERE geocoding, cached for an hour so repeated typing does not spend the HERE quota. Picking a place drops its pin on the map straight away (origin dot, destination ring) and moves the camera: it flies to a single pin, and fits both pins once both are picked. Pins are only placed on pick, not on every keystroke, because a pin that jumps around while typing, or lands on the wrong "Joliet", looks worse than none. `POST /api/routes` accepts `origin` and `destination` as typed text (geocoded) or as a picked place `{label, lng, lat}`, which is used as is, so the search uses exactly the spot that was pinned. Typing again clears the pick.
- **Forecast look (two options).** The weather card has a Smudge / Clouds switch. Smudge (the default) draws the forecast as four stacked flat lines of growing width and fading opacity around the route. Clouds draws it as soft puffs, as described above. Both use the same scores and follow the slider; only the chosen one is visible.
- **Look.** All panels share one frosted-glass style (faint green-grey tint, strong blur, thin top highlight). The sidebar scrolls but its scrollbar is hidden.
- **Route card weather line.** Each route card shows its weather along the road, start to end: one segment per checkpoint stretch in its risk color (width = miles of that stretch) as one continuous line whose colors blend smoothly (a gradient with a stop at the middle of each stretch), instead of a bar that only showed totals per level.
- **Route line simplification.** The route lines sent to the map are simplified on the server (Douglas-Peucker, each risk segment on its own so they still join without gaps). The tolerance grows with the trip length, from about 2 m up to about 7 m, so the line stays on the road even zoomed to street level (110 m cut corners visibly). Seattle to Miami (3,400 miles) went from 2.4 MB to about 630 KB and Chicago to Dallas from about 700 KB to 174 KB. Checkpoints, ETAs and weather still use the full-detail road; only the drawn line is simplified.
- **Same origin and destination.** `/api/routes` answers 400 "Origin and destination are the same place" when the two are closer than 0.1 miles, before calling HERE. The map also skips fitting an empty or single-point route, and an error boundary shows a Reload button instead of a blank page if anything else throws while rendering.
- **Slider and the numbers.** The slider recolors the ribbon instantly. Once it settles for about 350 ms, the same trip is analysed again for the later departure (`departure + N hours`), so the route cards, arrival times, recommendation, worst-stretch card and checkpoint popups all match the slider. The demo storm stays where the heatmap has it through `storm_start` (the original departure); without it the storm would move with the departure and the numbers would never change. Real weather needs nothing extra, since its forecast uses absolute times. Going back to hour 0 reuses the first result.
- **Phone layout (under 768 px).** The map is a fixed block on top, the panels scroll below it, and the forecast slider is pinned to the bottom. From 768 px up the panels float over the map as before. The map padding and the Mapbox attribution offset only apply on wide screens.
- **ETA** assumes constant speed over a route (duration spread evenly by distance). This can be refined with per-step durations from the routing API.

## Build Time

About 5 hours 20 minutes of work: from the first commit (17 Dec 2026, 14:28) to the last feature commit before we stopped (the favicon, 19:48 the same day). Later commits that day were bug fixes found in testing (route line simplification and tolerance).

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
- **Routing provider decision.** Tested OpenRouteService `driving-hgv` on 2026-12-17: it returned 3 routes for Lemont to Channahon (about 30 mi), but Chicago to St. Louis and Chicago to Dallas failed with error 2004 (alternative routes are limited to about 100 km). We switched to HERE, which supports truck alternatives at any distance. Note ORS also moved from `api.openrouteservice.org` (shut down) to `api.heigit.org/openrouteservice`.
- Mapbox Directions has no truck profile, so it is not used for routing.
- Vercel serverless timeouts: batch and parallelize weather calls. Move the backend to Render or Fly.io if needed.
- Gross vehicle weight for routing restrictions assumes a tractor-trailer tare added to the entered load weight (configurable). Weather risk rules use the entered load weight only.
- Forecast limit: handle trips that extend past the forecast window.
- Unit handling: request mph and inch from Open-Meteo. Snowfall is converted from cm/hr.

## Needed From Owner
- Mapbox public token
- HERE API key (`HERE_API_KEY` in `backend/.env`)
- Vercel account, and GitHub access for deploys
- Loom recording
