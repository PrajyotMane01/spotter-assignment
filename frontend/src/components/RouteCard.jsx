import { formatDuration, formatTime } from '../format'

export default function RouteCard({ route, index, selected, onSelect }) {
  return (
    <button
      type="button"
      onClick={() => onSelect(route.id)}
      className={`w-full rounded-2xl border p-4 text-left transition ${
        selected
          ? 'border-white/40 bg-white/10'
          : 'border-white/8 bg-white/3 hover:bg-white/6'
      }`}
    >
      <div className="flex items-baseline justify-between">
        <span className="text-xs font-light uppercase tracking-wider text-white/40">
          Route {index + 1}
        </span>
        <span className="text-xs font-light text-white/40">
          {route.checkpoints.length} checkpoints
        </span>
      </div>
      <div className="mt-1 flex items-baseline gap-4">
        <span className="text-3xl font-light tabular-nums">{formatDuration(route.duration_s)}</span>
        <span className="text-sm font-light text-white/60">{route.distance_miles} mi</span>
      </div>
      <p className="mt-1 text-xs font-light text-white/40">Arrives {formatTime(route.arrival)}</p>
    </button>
  )
}
