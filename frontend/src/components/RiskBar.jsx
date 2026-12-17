import { RISK_LEVELS } from '../risk'

// Weather line along the route, start to end. Each stretch of road sets the
// color at its middle, and the colors blend smoothly between stretches.
export default function RiskBar({ checkpoints, total }) {
  const stretches = checkpoints.filter((c) => c.segment_miles > 0)
  // Positions come from the stretch lengths, which add up to the route length
  const length = stretches.reduce((sum, c) => sum + c.segment_miles, 0)
  const stops = stretches.map((c, i) => {
    const before = stretches.slice(0, i).reduce((sum, s) => sum + s.segment_miles, 0)
    const middle = ((before + c.segment_miles / 2) / length) * 100
    return `${RISK_LEVELS[c.risk.level].color} ${middle.toFixed(2)}%`
  })
  const background = `linear-gradient(90deg, ${stops.join(', ')})`

  return (
    <div>
      <div className="h-1.5 w-full rounded-full" style={{ background }} />
      <div className="mt-1.5 flex justify-between text-[10px] font-light text-white/30">
        <span>Start</span>
        <span>{total} mi</span>
      </div>
    </div>
  )
}
