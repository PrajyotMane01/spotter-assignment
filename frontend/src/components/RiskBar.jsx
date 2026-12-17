import { RISK_LEVELS } from '../risk'

// Stacked bar: share of the route's miles at each risk level
export default function RiskBar({ milesByLevel, total }) {
  return (
    <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-white/10">
      {RISK_LEVELS.map(({ key, label, color }) => {
        const miles = milesByLevel[key] ?? 0
        if (!miles) return null
        return (
          <div
            key={key}
            title={`${label}: ${miles} mi`}
            style={{ width: `${(miles / total) * 100}%`, backgroundColor: color }}
          />
        )
      })}
    </div>
  )
}
