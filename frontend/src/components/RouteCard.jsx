import { formatDuration, formatTime } from '../format'
import RiskBar from './RiskBar'

export default function RouteCard({ route, recommended, selected, onSelect }) {
  const { risk } = route
  const flagged = risk.no_travel_miles + risk.severe_miles + risk.high_miles
  return (
    <button
      type="button"
      onClick={() => onSelect(route.id)}
      className={`w-full rounded-2xl border p-4 text-left transition ${
        selected ? 'border-white/40 bg-white/10' : 'border-white/8 bg-white/3 hover:bg-white/6'
      }`}
    >
      <div className="flex items-center justify-between">
        <span className="text-xs font-light uppercase tracking-wider text-white/40">
          Route {route.id + 1}
        </span>
        {recommended && (
          <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-black">
            Recommended
          </span>
        )}
      </div>
      <div className="mt-1 flex items-baseline gap-4">
        <span className="text-3xl font-light tabular-nums">{formatDuration(route.duration_s)}</span>
        <span className="text-sm font-light text-white/60">{route.distance_miles} mi</span>
      </div>
      <p className="mt-1 text-xs font-light text-white/40">Arrives {formatTime(route.arrival)}</p>
      <div className="mt-3">
        <RiskBar milesByLevel={risk.miles_by_level} total={route.distance_miles} />
        <p className="mt-1.5 text-xs font-light text-white/50">
          {risk.no_travel_miles > 0 && `${risk.no_travel_miles} mi No Travel · `}
          {flagged > 0
            ? `${risk.severe_miles} mi Severe · ${risk.high_miles} mi High`
            : 'No High or Severe weather'}
        </p>
      </div>
    </button>
  )
}
