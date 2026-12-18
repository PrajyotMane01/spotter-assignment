import { useEffect, useRef, useState } from 'react'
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
  // Counts searches, so the map only re-fits its view for a new search
  const [searchId, setSearchId] = useState(0)
  // The same trip re-analysed for a later departure, once the slider settles
  const [shifted, setShifted] = useState(null)
  const [shiftError, setShiftError] = useState(null) // { hour, message }

  // What the panels show: the planned departure, or the slider's departure once it has loaded
  const shown = forecastHour > 0 && shifted?.hour === forecastHour ? shifted.data : result

  useEffect(() => {
    if (forecastHour === 0 || !result || !lastTrip.current || shifted?.hour === forecastHour) return undefined
    let cancelled = false
    // Wait for the slider to settle, so dragging does not fire a request per hour
    const timer = setTimeout(async () => {
      try {
        const departure = new Date(new Date(result.departure).getTime() + forecastHour * 3_600_000)
        const data = await fetchRoutes({
          ...lastTrip.current,
          departure: departure.toISOString(),
          simulate: result.simulated,
          // The demo storm stays where the heatmap has it, however late you leave
          stormStart: result.departure,
        })
        if (cancelled) return
        setShiftError(null)
        setShifted({ hour: forecastHour, data })
      } catch (e) {
        if (cancelled) return
        setShiftError({
          hour: forecastHour,
          message: e instanceof TypeError ? 'Cannot reach the server.' : e.message,
        })
      }
    }, 350)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [forecastHour, result])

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
      setShifted(null)
      setShiftError(null)
      setSearchId((n) => n + 1)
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

  const failed = shiftError?.hour === forecastHour
  const updating = forecastHour > 0 && shifted?.hour !== forecastHour && !failed
  const shiftNote = updating
    ? 'Updating routes for this departure...'
    : failed
      ? `Could not update the routes for this departure: ${shiftError.message}`
      : null

  return (
    // On a phone the map is a fixed block on top and the panels scroll below it; from md up the panels float over the map
    <div className="relative flex h-full flex-col overflow-hidden md:block">
      <div className="relative z-0 h-[42dvh] shrink-0 md:absolute md:inset-0 md:h-auto">
        <MapView
          result={shown}
          selectedId={selectedId}
          heatmap={heatmap}
          forecastHour={forecastHour}
          showCheckpoints={showCheckpoints}
          pins={pins}
          forecastStyle={forecastStyle}
          searchId={searchId}
        />
      </div>
      <div className="relative z-10 flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-3 pb-40 md:contents">
        <Sidebar
          loading={loading}
          updating={updating}
          delay={forecastHour}
          error={error}
          result={shown}
          selectedId={selectedId}
          simulate={simulate}
          onPick={(field, place) => setPins((p) => ({ ...p, [field]: place }))}
          onSelect={setSelectedId}
          onSubmit={handleSubmit}
        />
        {/* The legend sets the column width; the insights card matches it */}
        <div className="flex w-full flex-col gap-2 md:absolute md:top-4 md:right-4 md:z-10 md:w-max md:items-end">
          <RiskLegend />
          <RouteInsights
            route={shown?.routes.find((r) => r.id === selectedId)}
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
      </div>
      <div className="fixed inset-x-3 bottom-3 z-20 md:absolute md:inset-x-auto md:bottom-6 md:left-[calc(396px+(100%-396px)/2)] md:-translate-x-1/2">
        <ForecastSlider
          hour={forecastHour}
          onChange={setForecastHour}
          start={heatmap?.start}
          status={heatmapStatus}
          error={heatmapError}
          note={shiftNote}
        />
      </div>
    </div>
  )
}

export default App
