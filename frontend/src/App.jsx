import { useRef, useState } from 'react'
import { fetchHeatmap, fetchRoutes } from './api'
import ForecastSlider from './components/ForecastSlider'
import MapView from './components/MapView'
import RiskLegend from './components/RiskLegend'
import RouteInsights from './components/RouteInsights'
import Sidebar from './components/Sidebar'

function App() {
  const [result, setResult] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [forecastHour, setForecastHour] = useState(0)
  const [heatmap, setHeatmap] = useState(null)
  const [heatmapStatus, setHeatmapStatus] = useState('idle')
  const [heatmapError, setHeatmapError] = useState(null)
  const [showCheckpoints, setShowCheckpoints] = useState(false)
  const [simulate, setSimulate] = useState(false)
  const [forecastStyle, setForecastStyle] = useState('smudge')
  // Places picked in the form, shown on the map before any search
  const [pins, setPins] = useState({ origin: null, destination: null })
  const latestRequest = useRef(0)
  const lastTrip = useRef(null)

  // The heatmap loads after the routes, so the routes appear without waiting for it
  const loadHeatmap = async (data, loadLb, requestId) => {
    setHeatmap(null)
    setHeatmapStatus('loading')
    setHeatmapError(null)
    setForecastHour(0)
    try {
      // One request for every route's corridor; remember which route each point is on
      const owners = data.routes.flatMap((route) => route.corridor.map(() => route.id))
      const forecast = await fetchHeatmap({
        points: data.routes.flatMap((route) => route.corridor),
        departure: data.departure,
        loadLb,
        simulate: data.simulated,
      })
      if (requestId !== latestRequest.current) return
      forecast.points.forEach((point, i) => (point.route = owners[i]))
      forecast.spacing_miles = data.corridor_spacing_miles
      setHeatmap(forecast)
      setHeatmapStatus('ready')
    } catch (e) {
      if (requestId !== latestRequest.current) return
      setHeatmapStatus('error')
      setHeatmapError(e instanceof TypeError ? 'Cannot reach the server.' : e.message)
    }
  }

  const handleSubmit = async (trip, useSimulation = simulate) => {
    lastTrip.current = trip
    const requestId = ++latestRequest.current
    setLoading(true)
    setError(null)
    try {
      const data = await fetchRoutes({ ...trip, simulate: useSimulation })
      if (requestId !== latestRequest.current) return false
      setResult(data)
      setSelectedId(data.recommended_id)
      loadHeatmap(data, trip.loadLb, requestId)
      return true
    } catch (e) {
      if (requestId !== latestRequest.current) return false
      setError(e instanceof TypeError ? 'Cannot reach the server. Is the backend running?' : e.message)
      return false
    } finally {
      if (requestId === latestRequest.current) setLoading(false)
    }
  }

  // Switching the storm on or off re-runs the last search with the new weather
  const handleSimulate = (on) => {
    setSimulate(on)
    if (lastTrip.current) handleSubmit(lastTrip.current, on)
  }

  return (
    <div className="relative h-full overflow-hidden">
      <MapView
        result={result}
        selectedId={selectedId}
        heatmap={heatmap}
        forecastHour={forecastHour}
        showCheckpoints={showCheckpoints}
        pins={pins}
        forecastStyle={forecastStyle}
      />
      <Sidebar
        loading={loading}
        error={error}
        result={result}
        selectedId={selectedId}
        simulate={simulate}
        onPick={(field, place) => setPins((p) => ({ ...p, [field]: place }))}
        onSelect={setSelectedId}
        onSubmit={handleSubmit}
      />
      {/* The legend sets the column width; the insights card matches it */}
      <div className="absolute top-4 right-4 z-10 flex w-max flex-col items-end gap-2">
        <RiskLegend />
        <RouteInsights
          route={result?.routes.find((r) => r.id === selectedId)}
          heatmap={heatmap}
          forecastHour={forecastHour}
          showCheckpoints={showCheckpoints}
          onCheckpoints={setShowCheckpoints}
          simulate={simulate}
          onSimulate={handleSimulate}
          forecastStyle={forecastStyle}
          onForecastStyle={setForecastStyle}
        />
      </div>
      <div className="absolute bottom-6 left-[calc(396px+(100%-396px)/2)] z-10 -translate-x-1/2">
        <ForecastSlider
          hour={forecastHour}
          onChange={setForecastHour}
          start={heatmap?.start}
          status={heatmapStatus}
          error={heatmapError}
        />
      </div>
    </div>
  )
}

export default App
