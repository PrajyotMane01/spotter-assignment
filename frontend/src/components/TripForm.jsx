import { useState } from 'react'

const fieldClass =
  'w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2.5 text-sm font-light text-white placeholder:text-white/30 outline-none transition focus:border-accent/60 focus:bg-white/8'

function Field({ label, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-light uppercase tracking-wider text-white/40">
        {label}
      </span>
      {children}
    </label>
  )
}

const shortPlace = (text) => text.split(',')[0].trim()

function Summary({ trip, simulate, onEdit }) {
  const when = new Date(`${trip.date}T${trip.time}`).toLocaleDateString([], {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  })
  return (
    <div className="flex items-center justify-between gap-3 rounded-2xl border border-white/10 bg-white/5 px-4 py-3">
      <div className="min-w-0">
        <p className="truncate text-base font-light text-white">
          {shortPlace(trip.origin)} <span className="text-white/40">→</span> {shortPlace(trip.destination)}
        </p>
        <p className="mt-0.5 truncate text-xs font-light text-white/50">
          {when} · {trip.time} · {Number(trip.loadLb).toLocaleString()} lb
          {simulate && <span className="ml-2 rounded-full bg-white/10 px-2 py-0.5">Simulated</span>}
        </p>
      </div>
      <button
        type="button"
        onClick={onEdit}
        className="shrink-0 rounded-full border border-white/15 px-3 py-1 text-xs font-light text-white/80 transition hover:bg-white/10"
      >
        Edit
      </button>
    </div>
  )
}

export default function TripForm({ loading, collapsed, simulate, onSimulate, onSubmit, onEdit }) {
  const [trip, setTrip] = useState({
    origin: '',
    destination: '',
    date: '',
    time: '',
    loadLb: '',
  })

  const update = (field) => (e) => setTrip({ ...trip, [field]: e.target.value })

  const simulateToggle = (
    <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-white/10 bg-white/5 px-3 py-2.5 transition hover:bg-white/8 select-none">
      <span>
        <span className="block text-sm font-light text-white">Simulate a storm</span>
        <span className="block text-xs font-light text-white/40">Demo weather instead of the real forecast</span>
      </span>
      <input
        type="checkbox"
        role="switch"
        checked={simulate}
        onChange={(e) => onSimulate(e.target.checked)}
        className="peer sr-only"
      />
      <span className="relative h-5 w-9 shrink-0 rounded-full bg-white/15 transition peer-checked:bg-white/80 peer-focus-visible:ring-2 peer-focus-visible:ring-white/60 after:absolute after:top-0.5 after:left-0.5 after:size-4 after:rounded-full after:bg-white after:transition peer-checked:after:translate-x-4 peer-checked:after:bg-black" />
    </label>
  )

  const swap = () => setTrip({ ...trip, origin: trip.destination, destination: trip.origin })

  const handleSubmit = (e) => {
    e.preventDefault()
    const { date, time, ...rest } = trip
    onSubmit({ ...rest, departure: `${date}T${time}`, loadLb: Number(trip.loadLb) })
  }

  if (collapsed) {
    return (
      <div className="space-y-3">
        <Summary trip={trip} simulate={simulate} onEdit={onEdit} />
        {simulateToggle}
      </div>
    )
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="relative space-y-3">
        <Field label="Origin">
          <input
            required
            className={`${fieldClass} pr-11`}
            placeholder="Lemont, IL"
            value={trip.origin}
            onChange={update('origin')}
          />
        </Field>
        <Field label="Destination">
          <input
            required
            className={`${fieldClass} pr-11`}
            placeholder="Channahon, IL"
            value={trip.destination}
            onChange={update('destination')}
          />
        </Field>
        <button
          type="button"
          onClick={swap}
          aria-label="Swap origin and destination"
          className="absolute top-1/2 right-2 z-10 grid size-7 -translate-y-1/2 place-items-center rounded-full border border-white/15 bg-[#161c1a] text-white/70 transition hover:bg-white/15 hover:text-white"
        >
          <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="M8 4v16M8 4 4 8M8 4l4 4M16 20V4M16 20l-4-4M16 20l4-4" />
          </svg>
        </button>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Date">
          <input
            required
            type="date"
            className={fieldClass}
            value={trip.date}
            onChange={update('date')}
          />
        </Field>
        <Field label="Time">
          <input
            required
            type="time"
            className={fieldClass}
            value={trip.time}
            onChange={update('time')}
          />
        </Field>
      </div>
      <Field label="Load (lb)">
        <input
          required
          type="number"
          min="0"
          step="100"
          className={fieldClass}
          placeholder="42000"
          value={trip.loadLb}
          onChange={update('loadLb')}
        />
      </Field>
      {simulateToggle}
      <button
        type="submit"
        disabled={loading}
        className="w-full rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-black transition hover:brightness-110 active:scale-[0.99] disabled:opacity-50"
      >
        {loading ? 'Finding routes...' : 'Find safest route'}
      </button>
    </form>
  )
}
