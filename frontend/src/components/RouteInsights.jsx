import { useState } from 'react'
import { formatTime } from '../format'
import { RISK_LEVELS } from '../risk'
import { scoreColor } from '../ribbon'
import SwitchRow from './SwitchRow'

const peak = (checkpoints, key) => Math.max(...checkpoints.map((c) => c[key]))

// Risk along the route at the chosen departure hour, as a thin colored line
function Profile({ scores }) {
  const W = 260
  const H = 48
  const x = (i) => (i / (scores.length - 1)) * W
  const y = (score) => H - 3 - (Math.min(score, 4) / 4) * (H - 6)
  const line = scores.map((s, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(s).toFixed(1)}`).join('')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-12 w-full" role="img" aria-label="Weather risk along the route">
      <defs>
        {/* userSpaceOnUse: a flat line has no height, and a box-sized gradient would not draw on it */}
        <linearGradient id="profile-stroke" gradientUnits="userSpaceOnUse" x1="0" x2={W} y1="0" y2="0">
          {scores.map((s, i) => (
            <stop key={i} offset={i / (scores.length - 1)} stopColor={scoreColor(s)} />
          ))}
        </linearGradient>
      </defs>
      <path d={`${line}L${W} ${H}L0 ${H}Z`} fill="url(#profile-stroke)" opacity="0.12" />
      <path d={line} fill="none" stroke="url(#profile-stroke)" strokeWidth="1.8" strokeLinejoin="round" />
    </svg>
  )
}

export default function RouteInsights({
  route,
  heatmap,
  forecastHour,
  showCheckpoints,
  onCheckpoints,
  simulate,
  onSimulate,
  forecastStyle,
  onForecastStyle,
}) {
  const [open, setOpen] = useState(true)
  const controls = (
    <div className="space-y-3 border-t border-white/10 pt-3">
      <SwitchRow
        label="Simulate a storm"
        hint="Demo weather instead of the real forecast"
        checked={simulate}
        onChange={onSimulate}
      />
      <SwitchRow label="Checkpoints" checked={showCheckpoints} onChange={onCheckpoints} />
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm font-light text-white">Forecast look</span>
        <div role="group" aria-label="Forecast look" className="flex rounded-full bg-white/8 p-0.5">
          {[
            ['smudge', 'Smudge'],
            ['clouds', 'Clouds'],
          ].map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={forecastStyle === value}
              onClick={() => onForecastStyle(value)}
              className={`rounded-full px-3 py-1 text-xs font-light transition ${
                forecastStyle === value ? 'bg-white/85 text-black' : 'text-white/60 hover:text-white'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
    </div>
  )

  // Before a search there is no route, only the controls
  if (!route) {
    return (
      <section className="glass w-0 min-w-full rounded-2xl p-4">
        <p className="mb-3 text-xs font-light uppercase tracking-wider text-white/40">Weather</p>
        <p className="mb-4 text-sm font-light text-white/60">
          Search a trip to see its worst stretch and peak conditions.
        </p>
        {controls}
      </section>
    )
  }

  const checkpoints = route.checkpoints
  const worst = checkpoints.reduce((a, c) =>
    c.risk.level > a.risk.level || (c.risk.level === a.risk.level && c.wind_mph > a.wind_mph) ? c : a,
  )
  const level = RISK_LEVELS[worst.risk.level]
  const calm = worst.risk.level === 0
  const scores = (heatmap?.points ?? [])
    .filter((p) => p.route === route.id)
    .map((p) => p.scores[forecastHour] ?? 0)

  return (
    <section className="glass w-0 min-w-full rounded-2xl p-4">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="flex w-full items-center justify-between text-left"
      >
        <span className="text-xs font-light uppercase tracking-wider text-white/40">
          Route {route.id + 1} · worst stretch
        </span>
        <span className="flex items-center gap-2 text-xs font-light" style={{ color: level.color }}>
          <span className="size-2 rounded-full" style={{ backgroundColor: level.color }} />
          {level.label}
        </span>
      </button>

      {open && (
        <div className="mt-3 space-y-4">
          <p className="text-sm font-light text-white/70">
            {calm ? (
              <>No weather concerns along this route.</>
            ) : (
              <>
                Mile <span className="text-white">{worst.mile}</span> at{' '}
                <span className="text-white">{formatTime(worst.eta)}</span>: {worst.wind_mph} mph wind
                {worst.rain_in_hr > 0 && `, ${worst.rain_in_hr} in/hr rain`}
                {worst.snow_in_hr > 0 && `, ${worst.snow_in_hr} in/hr snow`}.
              </>
            )}
          </p>

          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-xs font-light">
            {[
              ['Peak wind', `${peak(checkpoints, 'wind_mph')} mph`],
              ['Peak gust', `${peak(checkpoints, 'gust_mph')} mph`],
              ['Peak rain', `${peak(checkpoints, 'rain_in_hr')} in/hr`],
              ['Peak snow', `${peak(checkpoints, 'snow_in_hr')} in/hr`],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-white/40">{label}</dt>
                <dd className="mt-0.5 text-lg font-extralight tabular-nums text-white">{value}</dd>
              </div>
            ))}
          </dl>

          {scores.length > 1 && (
            <div>
              <p className="mb-1 text-xs font-light text-white/40">Risk along the route</p>
              <Profile scores={scores} />
              <div className="flex justify-between text-[10px] font-light text-white/30">
                <span>Start</span>
                <span>{route.distance_miles} mi</span>
              </div>
            </div>
          )}
        </div>
      )}
      <div className="mt-4">{controls}</div>
    </section>
  )
}
