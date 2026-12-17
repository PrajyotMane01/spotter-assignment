// Forecast "ribbon": the selected route drawn as one smooth line whose color
// follows the weather score along the road. The score at each sample point is
// blended into its neighbours with a Mapbox line gradient.
import { RISK_LEVELS } from './risk'

const FLAT = ['interpolate', ['linear'], ['line-progress'], 0, '#4ade80', 1, '#4ade80']
const PALETTE = RISK_LEVELS.map(({ color }) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)))

export const EMPTY_GRADIENT = FLAT

// Score 0-4 to a color, blending between neighbouring risk colors
export function scoreColor(score) {
  const s = Math.min(PALETTE.length - 1, Math.max(0, score))
  const k = Math.min(PALETTE.length - 2, Math.floor(s))
  const t = s - k
  const [a, b] = [PALETTE[k], PALETTE[k + 1]]
  return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join(',')})`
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
