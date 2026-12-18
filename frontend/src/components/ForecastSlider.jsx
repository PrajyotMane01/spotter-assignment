const MAX_HOURS = 48

function clock(startIso, hour) {
  const when = new Date(new Date(startIso).getTime() + hour * 3_600_000)
  return when.toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' })
}

function tick(startIso, hour) {
  const when = new Date(new Date(startIso).getTime() + hour * 3_600_000)
  return when.toLocaleString([], { weekday: 'short', hour: 'numeric' })
}

export default function ForecastSlider({ hour, onChange, start, status, error, note }) {
  const ready = status === 'ready'
  const hint = {
    idle: 'Plan a trip to see the weather you would meet along the route.',
    loading: 'Loading the 48 hour forecast...',
    error: error || 'The forecast heatmap could not be loaded.',
  }[status]

  return (
    <div className="glass w-full rounded-2xl px-4 py-3 md:w-[min(860px,calc(100vw-460px))] md:min-w-[320px] md:px-5 md:py-4">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="text-xs font-light uppercase tracking-wider text-white/40">
          Weather if you leave at
        </span>
        {ready ? (
          <span className="text-right">
            <span className="text-2xl font-light tabular-nums">{clock(start, hour)}</span>
            <span className="ml-2 text-sm text-white/40">{hour === 0 ? 'planned departure' : `+${hour}h later`}</span>
          </span>
        ) : (
          <span className="text-sm font-light text-white/50">{hint}</span>
        )}
      </div>
      <input
        type="range"
        min={0}
        max={MAX_HOURS}
        step={1}
        value={hour}
        disabled={!ready}
        onChange={(e) => onChange(Number(e.target.value))}
        aria-label="Hours to delay departure"
        className="w-full accent-accent disabled:opacity-30"
      />
      {note && <p className="mt-1 text-xs font-light text-white/50">{note}</p>}
      <div className="mt-1 flex justify-between text-[11px] font-light text-white/30">
        {[0, 12, 24, 36, 48].map((h) => (
          <span key={h} className={h === 12 || h === 36 ? 'hidden sm:inline' : undefined}>{ready ? tick(start, h) : h === 0 ? 'Depart' : `+${h}h`}</span>
        ))}
      </div>
    </div>
  )
}
