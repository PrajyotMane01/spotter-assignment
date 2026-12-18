import { useEffect, useRef } from 'react'
import mapboxgl from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'
import { formatTime } from '../format'
import { RISK_COLOR_EXPRESSION, RISK_LEVELS } from '../risk'
import {
  EMPTY_GRADIENT,
  cloudColor,
  cloudFeatures,
  cloudOpacity,
  cloudRadius,
  pointProgress,
  ribbonGradient,
  routePath,
} from '../ribbon'

const TOKEN = import.meta.env.VITE_MAPBOX_TOKEN

// Between Lemont and Channahon, IL
const INITIAL_CENTER = [-88.1, 41.55]
const INITIAL_ZOOM = 9
const EMPTY = { type: 'FeatureCollection', features: [] }
// Leave room for the sidebar when fitting routes
// Option 1, "smudge": stacked flat lines of growing width and fading opacity,
// widest first. Widths are pixels at zoom 9.
const SMUDGE_LAYERS = [
  { id: 'ribbon-smudge-4', width: 84, opacity: 0.07 },
  { id: 'ribbon-smudge-3', width: 60, opacity: 0.1 },
  { id: 'ribbon-smudge-2', width: 40, opacity: 0.14 },
  { id: 'ribbon-smudge-1', width: 24, opacity: 0.2 },
]

const DEFAULT_SPACING_MILES = 10
// Room for the side panel on a wide screen; on a phone the panels sit below the map
const fitPadding = (map) =>
  map.getContainer().clientWidth < 768
    ? { top: 30, right: 30, bottom: 30, left: 30 }
    : { top: 70, right: 70, bottom: 150, left: 440 }

function routeCollection(routes, selectedId) {
  return {
    type: 'FeatureCollection',
    features: routes.flatMap((route) =>
      route.segments.map((segment) => ({
        type: 'Feature',
        properties: { id: route.id, selected: route.id === selectedId, level: segment.level },
        geometry: { type: 'LineString', coordinates: segment.coords },
      })),
    ),
  }
}

function checkpointCollection(route) {
  return {
    type: 'FeatureCollection',
    features: (route?.checkpoints ?? []).map((c) => ({
      type: 'Feature',
      properties: {
        level: c.risk.level,
        mile: c.mile,
        eta: c.eta,
        wind: c.wind_mph,
        gust: c.gust_mph,
        rain: c.rain_in_hr,
        snow: c.snow_in_hr,
      },
      geometry: { type: 'Point', coordinates: [c.lng, c.lat] },
    })),
  }
}

// Origin and destination dots. Places picked in the form show straight away;
// otherwise the ends of the current search are shown.
function endpointCollection(origin, destination) {
  return {
    type: 'FeatureCollection',
    features: [
      { kind: 'origin', place: origin },
      { kind: 'destination', place: destination },
    ]
      .filter(({ place }) => place)
      .map(({ kind, place }) => ({
        type: 'Feature',
        properties: { kind },
        geometry: { type: 'Point', coordinates: [place.lng, place.lat] },
      })),
  }
}

function popupContent(p) {
  const level = RISK_LEVELS[p.level]
  const root = document.createElement('div')
  const row = (label, value) => {
    const line = document.createElement('div')
    line.className = 'popup-row'
    const l = document.createElement('span')
    l.textContent = label
    const v = document.createElement('span')
    v.textContent = value
    line.append(l, v)
    return line
  }
  const title = document.createElement('div')
  title.className = 'popup-title'
  const dot = document.createElement('span')
  dot.className = 'popup-dot'
  dot.style.backgroundColor = level.color
  title.append(dot, `${level.label} · mile ${p.mile}`)
  root.append(
    title,
    row('ETA', formatTime(p.eta)),
    row('Wind', `${p.wind} mph (gusts ${p.gust})`),
    row('Rain', `${p.rain} in/hr`),
    row('Snow', `${p.snow} in/hr`),
  )
  return root
}

function addLayers(map) {
  map.addSource('routes', { type: 'geojson', data: EMPTY })
  map.addSource('checkpoints', { type: 'geojson', data: EMPTY })
  map.addSource('endpoints', { type: 'geojson', data: EMPTY })
  map.addSource('ribbon', { type: 'geojson', data: EMPTY, lineMetrics: true })
  // Soft halo under the route lines. Only the selected route gets the forecast
  // ribbon; the other routes stay plain dashed lines.
  SMUDGE_LAYERS.forEach(({ id, width, opacity }) =>
    map.addLayer({
      id,
      type: 'line',
      source: 'ribbon',
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: {
        'line-width': ['interpolate', ['linear'], ['zoom'], 4, width * 0.45, 9, width],
        'line-opacity': opacity,
        'line-gradient': EMPTY_GRADIENT,
      },
    }),
  )
  // Option 2, "clouds": soft puffs along the selected route. Blurred circles
  // are used because blurred gradient lines drew jagged hairs.
  map.addSource('clouds', { type: 'geojson', data: EMPTY })
  map.addLayer({
    id: 'clouds',
    type: 'circle',
    source: 'clouds',
    paint: {
      'circle-radius': 12,
      'circle-blur': 1,
      'circle-color': '#4ade80',
      'circle-opacity': 0.3,
    },
  })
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
    paint: { 'line-color': RISK_COLOR_EXPRESSION, 'line-width': 5 },
  })
  // The forecast for the chosen departure hour, drawn over the risk line
  map.addLayer({
    id: 'ribbon',
    type: 'line',
    source: 'ribbon',
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-width': 6, 'line-gradient': EMPTY_GRADIENT },
  })
  map.addLayer({
    id: 'checkpoints',
    type: 'circle',
    source: 'checkpoints',
    layout: { visibility: 'none' },
    paint: {
      'circle-radius': 6,
      'circle-color': RISK_COLOR_EXPRESSION,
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

export default function MapView({
  result,
  selectedId,
  heatmap,
  forecastHour,
  showCheckpoints,
  pins,
  forecastStyle,
  searchId,
}) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const readyRef = useRef(false)
  const latest = useRef({ result, selectedId, heatmap, forecastHour, showCheckpoints, pins, forecastStyle })
  const popupRef = useRef(null)

  // Show only the chosen forecast look
  const applyForecastStyle = () => {
    const map = mapRef.current
    if (!map || !readyRef.current) return
    const clouds = latest.current.forecastStyle === 'clouds'
    SMUDGE_LAYERS.forEach(({ id }) => map.setLayoutProperty(id, 'visibility', clouds ? 'none' : 'visible'))
    map.setLayoutProperty('clouds', 'visibility', clouds ? 'visible' : 'none')
  }

  const syncEndpoints = () => {
    const map = mapRef.current
    if (!map || !readyRef.current) return
    const { result, pins } = latest.current
    map
      .getSource('endpoints')
      .setData(endpointCollection(pins?.origin ?? result?.origin, pins?.destination ?? result?.destination))
  }

  // Push the current routes into the map. Reads from `latest` so it is safe
  // to call from the map's load event as well as from effects.
  const sync = (fit) => {
    const map = mapRef.current
    if (!map || !readyRef.current) return
    const { result, selectedId } = latest.current
    const routes = result?.routes ?? []
    map.getSource('routes').setData(routeCollection(routes, selectedId))
    map.getSource('checkpoints').setData(checkpointCollection(routes.find((r) => r.id === selectedId)))
    syncEndpoints()

    if (!fit) return
    if (!result) return
    const bounds = new mapboxgl.LngLatBounds()
    routes.forEach((route) =>
      route.segments.forEach((segment) => segment.coords.forEach((point) => bounds.extend(point))),
    )
    // A route with no line (or a single point) has nothing to fit
    if (bounds.isEmpty()) return
    map.fitBounds(bounds, { padding: fitPadding(map), maxZoom: 14, duration: 800 })
  }

  // The ribbon's shape and sample positions only change with the route or the
  // forecast data; the slider only swaps the gradient colors.
  const ribbon = useRef(null)
  const paintRibbon = () => {
    const map = mapRef.current
    if (!map || !readyRef.current || !ribbon.current) return
    const { progress, points } = ribbon.current
    const gradient = ribbonGradient(progress, points, latest.current.forecastHour)
    map.setPaintProperty('ribbon', 'line-gradient', gradient)
    SMUDGE_LAYERS.forEach(({ id }) => map.setPaintProperty(id, 'line-gradient', gradient))
    const hour = latest.current.forecastHour
    map.setPaintProperty('clouds', 'circle-color', cloudColor(hour))
    map.setPaintProperty('clouds', 'circle-opacity', cloudOpacity(hour))
  }
  const syncRibbon = () => {
    const map = mapRef.current
    if (!map || !readyRef.current) return
    const { result, selectedId, heatmap } = latest.current
    const route = result?.routes.find((r) => r.id === selectedId)
    const points = (heatmap?.points ?? []).filter((p) => p.route === selectedId)
    if (!route || points.length < 2) {
      ribbon.current = null
      map.getSource('ribbon').setData(EMPTY)
      map.getSource('clouds').setData(EMPTY)
      return
    }
    const path = routePath(route)
    ribbon.current = { progress: pointProgress(path, points), points }
    map.getSource('ribbon').setData({
      type: 'Feature',
      properties: {},
      geometry: { type: 'LineString', coordinates: path },
    })
    const spacing = heatmap.spacing_miles ?? DEFAULT_SPACING_MILES
    map.getSource('clouds').setData(cloudFeatures(points, spacing))
    map.setPaintProperty('clouds', 'circle-radius', cloudRadius(spacing))
    paintRibbon()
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
      map.on('click', 'checkpoints', (e) => {
        const feature = e.features[0]
        popupRef.current?.remove()
        popupRef.current = new mapboxgl.Popup({ offset: 12, closeButton: false, maxWidth: '260px' })
          .setLngLat(feature.geometry.coordinates)
          .setDOMContent(popupContent(feature.properties))
          .addTo(map)
      })
      map.on('mouseenter', 'checkpoints', () => (map.getCanvas().style.cursor = 'pointer'))
      map.on('mouseleave', 'checkpoints', () => (map.getCanvas().style.cursor = ''))
      readyRef.current = true
      sync(true)
      applyForecastStyle()
      syncRibbon()
      map.setLayoutProperty('checkpoints', 'visibility', latest.current.showCheckpoints ? 'visible' : 'none')
    })
    return () => {
      readyRef.current = false
      mapRef.current = null
      map.remove()
    }
  }, [])

  // Keep `latest` current before the effects below read it
  useEffect(() => {
    latest.current = { result, selectedId, heatmap, forecastHour, showCheckpoints, pins, forecastStyle }
  })

  // New results: redraw and fit the view
  // Routes and checkpoints follow the result; the camera moves only for a new search
  useEffect(() => sync(false), [result])
  useEffect(() => sync(true), [searchId])
  // New forecast data, or another route chosen
  useEffect(() => syncRibbon(), [heatmap, selectedId, result])
  useEffect(() => applyForecastStyle(), [forecastStyle])
  // Checkpoints are off until the toggle is switched on
  useEffect(() => {
    const map = mapRef.current
    if (!map || !readyRef.current) return
    map.setLayoutProperty('checkpoints', 'visibility', showCheckpoints ? 'visible' : 'none')
    if (!showCheckpoints) popupRef.current?.remove()
  }, [showCheckpoints])
  // Slider moved: only the gradient colors change, so this stays cheap
  useEffect(() => paintRibbon(), [forecastHour])
  // A place was picked in the form: mark it and bring it into view
  useEffect(() => {
    const map = mapRef.current
    if (!map || !readyRef.current) return
    syncEndpoints()
    const picked = [pins?.origin, pins?.destination].filter(Boolean)
    const samePlace = picked.length === 2 && picked[0].lng === picked[1].lng && picked[0].lat === picked[1].lat
    if (picked.length === 2 && !samePlace) {
      const bounds = new mapboxgl.LngLatBounds()
      picked.forEach((place) => bounds.extend([place.lng, place.lat]))
      map.fitBounds(bounds, { padding: fitPadding(map), maxZoom: 11, duration: 900 })
    } else if (picked.length >= 1) {
      map.flyTo({ center: [picked[0].lng, picked[0].lat], zoom: 9, padding: fitPadding(map), duration: 900 })
    }
  }, [pins])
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
