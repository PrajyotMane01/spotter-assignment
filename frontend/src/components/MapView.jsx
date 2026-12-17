import { useEffect, useRef } from 'react'
import mapboxgl from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'
import { formatTime } from '../format'
import { RISK_COLOR_EXPRESSION, RISK_LEVELS } from '../risk'

const TOKEN = import.meta.env.VITE_MAPBOX_TOKEN

// Between Lemont and Channahon, IL
const INITIAL_CENTER = [-88.1, 41.55]
const INITIAL_ZOOM = 9
const EMPTY = { type: 'FeatureCollection', features: [] }
// Leave room for the sidebar when fitting routes
// Heatmap kernel radius is about twice the sample spacing, so neighbouring points
// blend into a band. It is converted to pixels at each zoom so the band keeps its
// real-world width.
const MILES_TO_M = 1609.344
const HEAT_RADIUS_PER_SPACING = 1.9
const HEAT_RADIUS_MAX_PX = 220
const HEAT_ZOOMS = [3, 5, 7, 9, 11, 13]

function heatRadius(spacingMiles) {
  const radiusM = spacingMiles * MILES_TO_M * HEAT_RADIUS_PER_SPACING
  return [
    'interpolate',
    ['linear'],
    ['zoom'],
    ...HEAT_ZOOMS.flatMap((zoom) => [
      zoom,
      Math.min(radiusM / ((78271.5 * Math.cos((40 * Math.PI) / 180)) / 2 ** zoom), HEAT_RADIUS_MAX_PX),
    ]),
  ]
}
const DEFAULT_SPACING_MILES = 10

// Same colors as the risk levels. Weight is score / 4, so each risk band covers a
// quarter of the 0-1 range: Low 0-0.25, Moderate 0.25-0.5, High 0.5-0.75, Severe
// 0.75-1. With the intensity below, density tracks weight along a single route.
const heatColor = [
  'interpolate',
  ['linear'],
  ['heatmap-density'],
  0, 'rgba(74, 222, 128, 0)',
  0.03, 'rgba(74, 222, 128, 0.3)',
  0.15, 'rgba(74, 222, 128, 0.7)',
  0.3, 'rgba(74, 222, 128, 0.75)',
  0.375, 'rgba(217, 223, 222, 0.8)',
  0.5, 'rgba(217, 223, 222, 0.8)',
  0.625, 'rgba(251, 146, 60, 0.85)',
  0.75, 'rgba(251, 146, 60, 0.88)',
  0.875, 'rgba(239, 68, 68, 0.9)',
  1, 'rgba(192, 38, 211, 0.95)',
]

// Routes that are not selected: the same band in neutral grey
const heatGrey = [
  'interpolate',
  ['linear'],
  ['heatmap-density'],
  0, 'rgba(150, 160, 158, 0)',
  0.1, 'rgba(150, 160, 158, 0.18)',
  0.5, 'rgba(150, 160, 158, 0.3)',
  1, 'rgba(150, 160, 158, 0.36)',
]

const routeFilter = (selectedId, selected) => [selected ? '==' : '!=', ['get', 'route'], selectedId ?? -1]

function heatWeight(hour, maxScore) {
  return ['/', ['coalesce', ['get', `h${hour}`], 0], maxScore]
}

function heatCollection(heatmap) {
  return {
    type: 'FeatureCollection',
    features: (heatmap?.points ?? []).map((point) => ({
      type: 'Feature',
      properties: {
        route: point.route,
        ...Object.fromEntries(point.scores.map((score, hour) => [`h${hour}`, score])),
      },
      geometry: { type: 'Point', coordinates: [point.lng, point.lat] },
    })),
  }
}

const FIT_PADDING = { top: 70, right: 70, bottom: 150, left: 440 }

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
  map.addSource('weather', { type: 'geojson', data: EMPTY })
  // Under the routes, so the route lines stay readable. Unselected routes get a
  // grey band; the selected route gets the colored forecast.
  const heatPaint = (color, weight) => ({
    'heatmap-weight': weight,
    'heatmap-radius': heatRadius(DEFAULT_SPACING_MILES),
    'heatmap-intensity': 1.25,
    'heatmap-color': color,
    'heatmap-opacity': ['interpolate', ['linear'], ['zoom'], 9, 0.9, 13, 0.4],
  })
  map.addLayer({
    id: 'weather-heat-other',
    type: 'heatmap',
    source: 'weather',
    filter: routeFilter(null, false),
    paint: heatPaint(heatGrey, 0.6),
  })
  map.addLayer({
    id: 'weather-heat',
    type: 'heatmap',
    source: 'weather',
    filter: routeFilter(null, true),
    paint: heatPaint(heatColor, heatWeight(0, 4)),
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

export default function MapView({ result, selectedId, heatmap, forecastHour, showCheckpoints }) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const readyRef = useRef(false)
  const latest = useRef({ result, selectedId, heatmap, forecastHour, showCheckpoints })
  const popupRef = useRef(null)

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
    map.setFilter('weather-heat', routeFilter(selectedId, true))
    map.setFilter('weather-heat-other', routeFilter(selectedId, false))

    if (!fit) return
    if (!result) return
    const bounds = new mapboxgl.LngLatBounds()
    routes.forEach((route) =>
      route.segments.forEach((segment) => segment.coords.forEach((point) => bounds.extend(point))),
    )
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
      map.getSource('weather').setData(heatCollection(latest.current.heatmap))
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
    latest.current = { result, selectedId, heatmap, forecastHour, showCheckpoints }
  })

  // New results: redraw and fit the view
  useEffect(() => sync(true), [result])
  // New forecast data
  useEffect(() => {
    const map = mapRef.current
    if (!map || !readyRef.current) return
    map.getSource('weather').setData(heatCollection(heatmap))
    const radius = heatRadius(heatmap?.spacing_miles ?? DEFAULT_SPACING_MILES)
    map.setPaintProperty('weather-heat', 'heatmap-radius', radius)
    map.setPaintProperty('weather-heat-other', 'heatmap-radius', radius)
  }, [heatmap])
  // Checkpoints are off until the toggle is switched on
  useEffect(() => {
    const map = mapRef.current
    if (!map || !readyRef.current) return
    map.setLayoutProperty('checkpoints', 'visibility', showCheckpoints ? 'visible' : 'none')
    if (!showCheckpoints) popupRef.current?.remove()
  }, [showCheckpoints])
  // Slider moved: only the weight expression changes, so this stays cheap
  const maxScore = heatmap?.max_score ?? 4
  useEffect(() => {
    const map = mapRef.current
    if (!map || !readyRef.current) return
    map.setPaintProperty('weather-heat', 'heatmap-weight', heatWeight(forecastHour, maxScore))
  }, [forecastHour, maxScore])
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
