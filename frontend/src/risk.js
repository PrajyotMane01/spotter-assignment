// Index = risk level from the API (0 Low ... 4 No Travel)
export const RISK_LEVELS = [
  { key: 'low', label: 'Low', color: '#4ade80' },
  { key: 'moderate', label: 'Moderate', color: '#d9dfde' },
  { key: 'high', label: 'High', color: '#fb923c' },
  { key: 'severe', label: 'Severe', color: '#ef4444' },
  { key: 'no_travel', label: 'No Travel', color: '#c026d3' },
]

// Mapbox expression: color by a numeric `level` property
export const RISK_COLOR_EXPRESSION = [
  'match',
  ['get', 'level'],
  ...RISK_LEVELS.slice(0, -1).flatMap((l, i) => [i, l.color]),
  RISK_LEVELS[RISK_LEVELS.length - 1].color,
]
