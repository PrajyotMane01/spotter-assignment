import { useEffect, useRef } from 'react'
import mapboxgl from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'

const TOKEN = import.meta.env.VITE_MAPBOX_TOKEN

// Between Lemont and Channahon, IL
const INITIAL_CENTER = [-88.1, 41.55]
const INITIAL_ZOOM = 9
const EMPTY = { type: 'FeatureCollection', features: [] }
// Leave room for the sidebar when fitting routes
const FIT_PADDING = { top: 70, right: 70, bottom: 150, left: 440 }

function routeCollection(routes, selectedId) {
  return {
    type: 'FeatureCollection',
    features: routes.map((route) => ({
      type: 'Feature',
      properties: { id: route.id, selected: route.id === selectedId },
      geometry: { type: 'LineString', coordinates: route.geometry },
    })),
  }
}

function checkpointCollection(route) {
  return {
    type: 'FeatureCollection',
    features: (route?.checkpoints ?? []).map((c) => ({
      type: 'Feature',
      properties: { mile: c.mile },
      geometry: { type: 'Point', coordinates: [c.lng, c.lat] },
    })),
  }
}

function endpointCollection(result) {
  return {
    type: 'FeatureCollection',
    features: result
      ? [
          { kind: 'origin', place: result.origin },
          { kind: 'destination', place: result.destination },
        ].map(({ kind, place }) => ({
          type: 'Feature',
          properties: { kind },
          geometry: { type: 'Point', coordinates: [place.lng, place.lat] },
        }))
      : [],
  }
}

function addLayers(map) {
  map.addSource('routes', { type: 'geojson', data: EMPTY })
  map.addSource('checkpoints', { type: 'geojson', data: EMPTY })
  map.addSource('endpoints', { type: 'geojson', data: EMPTY })
  map.addLayer({
    id: 'routes-alt',
    type: 'line',
    source: 'routes',
    filter: ['!', ['get', 'selected']],
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': '#8b9795', 'line-width': 3, 'line-dasharray': [2, 2], 'line-opacity': 0.8 },
  })
  map.addLayer({
    id: 'routes-selected',
    type: 'line',
    source: 'routes',
    filter: ['get', 'selected'],
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': '#ffffff', 'line-width': 5 },
  })
  map.addLayer({
    id: 'checkpoints',
    type: 'circle',
    source: 'checkpoints',
    paint: {
      'circle-radius': 5,
      'circle-color': '#ffffff',
      'circle-stroke-color': '#0b0f0e',
      'circle-stroke-width': 2,
    },
  })

  // Origin: solid dot. Destination: ring with a dot. Both have a soft halo.
  // Drawn by the map itself, so they stay locked to the route while zooming.
  const isOrigin = ['==', ['get', 'kind'], 'origin']
  const isDestination = ['==', ['get', 'kind'], 'destination']
  map.addLayer({
    id: 'endpoints-halo',
    type: 'circle',
    source: 'endpoints',
    paint: { 'circle-radius': 14, 'circle-color': '#ffffff', 'circle-opacity': 0.22 },
  })
  map.addLayer({
    id: 'origin',
    type: 'circle',
    source: 'endpoints',
    filter: isOrigin,
    paint: {
      'circle-radius': 8,
      'circle-color': '#ffffff',
      'circle-stroke-color': '#0b0f0e',
      'circle-stroke-width': 3,
    },
  })
  map.addLayer({
    id: 'destination-ring',
    type: 'circle',
    source: 'endpoints',
    filter: isDestination,
    paint: {
      'circle-radius': 9,
      'circle-color': '#0b0f0e',
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 2.5,
    },
  })
  map.addLayer({
    id: 'destination-dot',
    type: 'circle',
    source: 'endpoints',
    filter: isDestination,
    paint: { 'circle-radius': 4, 'circle-color': '#ffffff' },
  })
}

export default function MapView({ result, selectedId }) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const readyRef = useRef(false)
  const latest = useRef({ result, selectedId })

  // Push the current routes into the map. Reads from `latest` so it is safe
  // to call from the map's load event as well as from effects.
  const sync = (fit) => {
    const map = mapRef.current
    if (!map || !readyRef.current) return
    const { result, selectedId } = latest.current
    const routes = result?.routes ?? []
    map.getSource('routes').setData(routeCollection(routes, selectedId))
    map.getSource('checkpoints').setData(checkpointCollection(routes.find((r) => r.id === selectedId)))
    map.getSource('endpoints').setData(endpointCollection(result))

    if (!fit) return
    if (!result) return
    const bounds = new mapboxgl.LngLatBounds()
    routes.forEach((route) => route.geometry.forEach((point) => bounds.extend(point)))
    map.fitBounds(bounds, { padding: FIT_PADDING, duration: 800 })
  }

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
    mapRef.current = map
    map.addControl(new mapboxgl.NavigationControl({ showCompass: false }), 'bottom-right')
    map.addControl(new mapboxgl.AttributionControl({ compact: true }), 'bottom-left')
    map.on('load', () => {
      addLayers(map)
      readyRef.current = true
      sync(true)
    })
    return () => {
      readyRef.current = false
      mapRef.current = null
      map.remove()
    }
  }, [])

  // Keep `latest` current before the effects below read it
  useEffect(() => {
    latest.current = { result, selectedId }
  })

  // New results: redraw and fit the view
  useEffect(() => sync(true), [result])
  // Selecting another route: redraw only
  useEffect(() => sync(false), [selectedId])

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
