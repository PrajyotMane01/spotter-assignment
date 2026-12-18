import { RISK_LEVELS } from '../risk'

export default function RiskLegend() {
  return (
    <ul className="glass flex flex-wrap items-center justify-center gap-x-4 gap-y-1 rounded-3xl px-4 py-2 text-xs font-light text-white/70 md:rounded-full">
      {RISK_LEVELS.map(({ key, label, color }) => (
        <li key={key} className="flex items-center gap-1.5">
          <span className="size-2 rounded-full" style={{ backgroundColor: color }} />
          {label}
        </li>
      ))}
    </ul>
  )
}
