import { useEffect, useState } from 'react'

const API_URL = import.meta.env.VITE_API_URL

function App() {
  const [status, setStatus] = useState('checking...')

  useEffect(() => {
    fetch(`${API_URL}/api/health`)
      .then((res) => res.json())
      .then((data) => setStatus(data.status))
      .catch(() => setStatus('unreachable'))
  }, [])

  return (
    <main className="p-8">
      <h1 className="text-2xl font-bold">Weather-Aware Truck Routing</h1>
      <p className="mt-2 text-gray-600">Backend status: {status}</p>
    </main>
  )
}

export default App
