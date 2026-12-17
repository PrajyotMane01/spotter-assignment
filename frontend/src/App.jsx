import { useRef, useState } from 'react'
import { fetchRoutes } from './api'
import ForecastSlider from './components/ForecastSlider'
import MapView from './components/MapView'
import RiskLegend from './components/RiskLegend'
import Sidebar from './components/Sidebar'

function App() {
  const [result, setResult] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [forecastHour, setForecastHour] = useState(0)
  const latestRequest = useRef(0)

  const handleSubmit = async (trip) => {
    const requestId = ++latestRequest.current
    setLoading(true)
    setError(null)
    try {
      const data = await fetchRoutes(trip)
      if (requestId !== latestRequest.current) return
      setResult(data)
      setSelectedId(data.routes[0]?.id ?? null)
    } catch (e) {
      if (requestId !== latestRequest.current) return
      setError(e instanceof TypeError ? 'Cannot reach the server. Is the backend running?' : e.message)
    } finally {
      if (requestId === latestRequest.current) setLoading(false)
    }
  }

  return (
    <div className="relative h-full overflow-hidden">
      <MapView result={result} selectedId={selectedId} />
      <Sidebar
        loading={loading}
        error={error}
        result={result}
        selectedId={selectedId}
        onSelect={setSelectedId}
        onSubmit={handleSubmit}
      />
      <div className="absolute top-4 right-4 z-10">
        <RiskLegend />
      </div>
      <div className="absolute bottom-6 left-[calc(396px+(100%-396px)/2)] z-10 -translate-x-1/2">
        <ForecastSlider hour={forecastHour} onChange={setForecastHour} />
      </div>
    </div>
  )
}

export default App
