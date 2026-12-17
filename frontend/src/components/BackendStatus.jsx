import { useEffect, useState } from 'react'

const API_URL = import.meta.env.VITE_API_URL

export default function BackendStatus() {
  const [status, setStatus] = useState('checking')

  useEffect(() => {
    fetch(`${API_URL}/api/health`)
      .then((res) => res.json())
      .then((data) => setStatus(data.status === 'ok' ? 'online' : 'error'))
      .catch(() => setStatus('offline'))
  }, [])

  const dot = { online: 'bg-risk-low', checking: 'bg-risk-moderate', offline: 'bg-risk-severe', error: 'bg-risk-severe' }[status]

  return (
    <span className="flex items-center gap-1.5 text-xs font-light text-white/50">
      <span className={`size-1.5 rounded-full ${dot}`} />
      API {status}
    </span>
  )
}
