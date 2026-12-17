import { RISK_LEVELS } from '../risk'

// Weather line along the route, start to end. Each stretch of road is drawn in
// its risk color, with a fine tick scale underneath.
export default function RiskBar({ checkpoints, total }) {
  const stretches = checkpoints.filter((c) => c.segment_miles > 0)
  // Widths come from the stretch lengths, which add up to the route length
  const length = stretches.reduce((sum, c) => sum + c.segment_miles, 0)
  return (
    <div>
      <div className="flex h-1.5 w-full gap-px overflow-hidden rounded-full">
        {stretches.map((c) => {
          const { label, color } = RISK_LEVELS[c.risk.level]
          return (
            <div
              key={c.mile}
              title={`Mile ${c.mile}: ${label}`}
              style={{ width: `${(c.segment_miles / length) * 100}%`, backgroundColor: color }}
            />
          )
        })}
      </div>
      <div className="mt-1 flex h-1 w-full gap-px">
        {stretches.map((c) => (
          <div
            key={c.mile}
            style={{
              width: `${(c.segment_miles / length) * 100}%`,
              backgroundImage:
                'repeating-linear-gradient(90deg, rgba(255,255,255,.28) 0 1px, transparent 1px 5px)',
            }}
          />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-[10px] font-light text-white/30">
        <span>Start</span>
        <span>{total} mi</span>
      </div>
    </div>
  )
}
