const MAX_HOURS = 48

export default function ForecastSlider({ hour, onChange }) {
  return (
    <div className="glass w-[min(560px,calc(100vw-2rem))] rounded-2xl px-5 py-4">
      <div className="mb-2 flex items-baseline justify-between">
        <span className="text-xs font-light uppercase tracking-wider text-white/40">
          Forecast
        </span>
        <span className="text-2xl font-light tabular-nums">
          {hour === 0 ? 'Now' : `+${hour}`}
          {hour !== 0 && <span className="ml-1 text-sm text-white/40">h</span>}
        </span>
      </div>
      <input
        type="range"
        min={0}
        max={MAX_HOURS}
        step={1}
        value={hour}
        onChange={(e) => onChange(Number(e.target.value))}
        aria-label="Forecast hour"
        className="w-full accent-accent"
      />
      <div className="mt-1 flex justify-between text-[11px] font-light text-white/30">
        {[0, 12, 24, 36, 48].map((h) => (
          <span key={h}>{h}h</span>
        ))}
      </div>
    </div>
  )
}
