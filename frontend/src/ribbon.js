// Forecast "ribbon": the selected route drawn as one smooth line whose color
// follows the weather score along the road. The score at each sample point is
// blended into its neighbours with a Mapbox line gradient.
import { RISK_LEVELS } from './risk'

const FLAT = ['interpolate', ['linear'], ['line-progress'], 0, '#4ade80', 1, '#4ade80']

export const EMPTY_GRADIENT = FLAT

// Score 0-4 to the color of its risk level. Inside a band the color stays that
// level's color, so the ribbon matches the route cards and legend; the gradient
// only blends where the level actually changes.
export function scoreColor(score) {
  return RISK_LEVELS[Math.min(RISK_LEVELS.length - 1, Math.max(0, Math.floor(score + 1e-9)))].color
}

// The route as one continuous line of [lng, lat]
export function routePath(route) {
  return route.segments.flatMap((segment, i) => (i ? segment.coords.slice(1) : segment.coords))
}

const distance = (a, b) => Math.hypot((b[0] - a[0]) * Math.cos((a[1] * Math.PI) / 180), b[1] - a[1])

// How far along the line (0 to 1) each sample point sits. Points are in route
// order, so the search only moves forward.
export function pointProgress(path, points) {
  const cumulative = [0]
  for (let i = 1; i < path.length; i++) cumulative.push(cumulative[i - 1] + distance(path[i - 1], path[i]))
  const total = cumulative[cumulative.length - 1] || 1
  const window = Math.ceil((path.length / points.length) * 4)

  let from = 0
  const progress = points.map((point) => {
    let best = from
    let bestDistance = Infinity
    for (let i = from; i < Math.min(path.length, from + window); i++) {
      const d = distance(path[i], [point.lng, point.lat])
      if (d < bestDistance) [best, bestDistance] = [i, d]
    }
    from = best
    return cumulative[best] / total
  })
  // Gradient stops must increase, and cover the whole line
  progress[0] = 0
  progress[progress.length - 1] = 1
  for (let i = 1; i < progress.length; i++) progress[i] = Math.max(progress[i], progress[i - 1] + 1e-6)
  return progress
}

// Mapbox line-gradient expression for the scores at one departure hour
export function ribbonGradient(progress, points, hour) {
  if (points.length < 2) return FLAT
  return [
    'interpolate',
    ['linear'],
    ['line-progress'],
    ...points.flatMap((point, i) => [progress[i], scoreColor(point.scores[hour] ?? 0)]),
  ]
}

// ---- Clouds: soft puffs scattered along the route, colored by the forecast ----

const MILES_TO_M = 1609.344
const PUFFS_PER_POINT = 7
const PUFF_HOURS = 49

// Small deterministic random numbers, so the clouds look the same every time
function random(seed) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

// Puffs around each forecast point: spread along and across the road, with
// random sizes. Every puff carries its point's scores for all hours (h0..h48).
export function cloudFeatures(points, spacingMiles) {
  const spread = spacingMiles * MILES_TO_M
  const features = []
  points.forEach((point, i) => {
    const next = points[i + 1] ?? point
    const prev = points[i - 1] ?? point
    const cos = Math.cos((point.lat * Math.PI) / 180)
    const dx = (next.lng - prev.lng) * cos
    const dy = next.lat - prev.lat
    const length = Math.hypot(dx, dy) || 1
    const [ux, uy] = [dx / length, dy / length] // along the road
    const props = Object.fromEntries(
      Array.from({ length: PUFF_HOURS }, (_, h) => [`h${h}`, point.scores[h] ?? 0]),
    )
    const rand = random(i * 7919 + 13)
    for (let k = 0; k < PUFFS_PER_POINT; k++) {
      const along = (rand() - 0.5) * spread
      const across = (rand() + rand() + rand() - 1.5) * 0.9 * spread // bunched near the road
      const metersX = ux * along - uy * across
      const metersY = uy * along + ux * across
      features.push({
        type: 'Feature',
        properties: { ...props, r: 0.5 + rand() * 1.0, o: 0.4 + rand() * 0.6 },
        geometry: {
          type: 'Point',
          coordinates: [
            point.lng + metersX / (111320 * cos),
            point.lat + metersY / 111320,
          ],
        },
      })
    }
  })
  return { type: 'FeatureCollection', features }
}

// Puff size is set in meters on the ground, so clouds keep their real size as you zoom
export function cloudRadius(spacingMiles) {
  const meters = spacingMiles * MILES_TO_M * 0.8
  const perPixel = (zoom) => (78271.5 * Math.cos((38 * Math.PI) / 180)) / 2 ** zoom
  // Never smaller than a minimum on screen, so clouds still read when zoomed out
  const MIN_PX = { 3: 7, 5: 10, 7: 15 }
  return [
    'interpolate',
    ['linear'],
    ['zoom'],
    ...[3, 5, 7, 9, 11, 13].flatMap((zoom) => [
      zoom,
      ['*', ['get', 'r'], Math.min(Math.max(meters / perPixel(zoom), MIN_PX[zoom] ?? 0), 170)],
    ]),
  ]
}

export function cloudColor(hour) {
  const score = ['get', `h${hour}`]
  return ['step', score, ...RISK_LEVELS.slice(0, 1).map((l) => l.color), ...RISK_LEVELS.slice(1).flatMap((l, i) => [i + 1, l.color])]
}

// Calm weather makes faint clouds, so storms stand out
export function cloudOpacity(hour) {
  return ['*', ['get', 'o'], ['interpolate', ['linear'], ['get', `h${hour}`], 0, 0.1, 2, 0.2, 4, 0.32]]
}
