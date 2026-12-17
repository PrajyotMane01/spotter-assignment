import { useEffect, useRef } from 'react'
import mapboxgl from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'

const TOKEN = import.meta.env.VITE_MAPBOX_TOKEN

// Between Lemont and Channahon, IL
const INITIAL_CENTER = [-88.1, 41.55]
const INITIAL_ZOOM = 9

export default function MapView() {
  const containerRef = useRef(null)

  useEffect(() => {
    if (!TOKEN) return
    mapboxgl.accessToken = TOKEN
    const map = new mapboxgl.Map({
      container: containerRef.current,
      style: 'mapbox://styles/mapbox/dark-v11',
      center: INITIAL_CENTER,
      zoom: INITIAL_ZOOM,
      attributionControl: false,
    })
    map.addControl(new mapboxgl.NavigationControl({ showCompass: false }), 'bottom-right')
    map.addControl(new mapboxgl.AttributionControl({ compact: true }), 'bottom-left')
    return () => map.remove()
  }, [])

  if (!TOKEN) {
    return (
      <div className="absolute inset-0 grid place-items-center bg-[radial-gradient(circle_at_60%_40%,#16201d,#07090a_70%)]">
        <p className="glass max-w-sm rounded-2xl px-5 py-4 text-center text-sm font-light text-white/70">
          Add <code className="text-accent">VITE_MAPBOX_TOKEN</code> to{' '}
          <code className="text-accent">frontend/.env.development</code> to load the map.
        </p>
      </div>
    )
  }

  // mapbox-gl.css forces position: relative on the map element, so the
  // absolutely positioned wrapper gives it a size.
  return (
    <div className="absolute inset-0">
      <div ref={containerRef} className="h-full w-full" />
    </div>
  )
}
