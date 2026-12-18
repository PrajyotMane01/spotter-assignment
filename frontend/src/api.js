const API_URL = import.meta.env.VITE_API_URL

export async function fetchRoutes({ origin, destination, departure, loadLb, simulate, stormStart }) {
  const response = await fetch(`${API_URL}/api/routes`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      origin,
      destination,
      departure: new Date(departure).toISOString(),
      load_lb: loadLb,
      simulate: Boolean(simulate),
      ...(stormStart && { storm_start: stormStart }),
    }),
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`)
  return data
}

export async function fetchHeatmap({ points, departure, loadLb, simulate }) {
  const response = await fetch(`${API_URL}/api/heatmap`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ points, departure, load_lb: loadLb, simulate: Boolean(simulate) }),
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`)
  return data
}

// Place suggestions for what the user has typed so far
export async function fetchPlaces(query, signal) {
  const response = await fetch(`${API_URL}/api/places?q=${encodeURIComponent(query)}`, { signal })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`)
  return data.places
}
