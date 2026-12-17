const RISK_LEVELS = [
  { key: 'low', label: 'Low', color: 'bg-risk-low' },
  { key: 'moderate', label: 'Moderate', color: 'bg-risk-moderate' },
  { key: 'high', label: 'High', color: 'bg-risk-high' },
  { key: 'severe', label: 'Severe', color: 'bg-risk-severe' },
  { key: 'no-travel', label: 'No Travel', color: 'bg-risk-no-travel' },
]

export default function RiskLegend() {
  return (
    <ul className="glass flex items-center gap-4 rounded-full px-4 py-2 text-xs font-light text-white/70">
      {RISK_LEVELS.map(({ key, label, color }) => (
        <li key={key} className="flex items-center gap-1.5">
          <span className={`size-2 rounded-full ${color}`} />
          {label}
        </li>
      ))}
    </ul>
  )
}
