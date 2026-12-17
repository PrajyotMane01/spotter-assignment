import { useState } from 'react'
import ForecastSlider from './components/ForecastSlider'
import MapView from './components/MapView'
import RiskLegend from './components/RiskLegend'
import Sidebar from './components/Sidebar'

function App() {
  const [trip, setTrip] = useState(null)
  const [forecastHour, setForecastHour] = useState(0)

  return (
    <div className="relative h-full overflow-hidden">
      <MapView />
      <Sidebar trip={trip} onSubmit={setTrip} />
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
