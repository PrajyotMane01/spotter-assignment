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

export default function TripForm({ loading, onSubmit }) {
  const [trip, setTrip] = useState({
    origin: '',
    destination: '',
    date: '',
    time: '',
    loadLb: '',
    simulate: false,
  })

  const update = (field) => (e) => setTrip({ ...trip, [field]: e.target.value })

  const handleSubmit = (e) => {
    e.preventDefault()
    const { date, time, ...rest } = trip
    onSubmit({ ...rest, departure: `${date}T${time}`, loadLb: Number(trip.loadLb) })
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <Field label="Origin">
        <input
          required
          className={fieldClass}
          placeholder="Lemont, IL"
          value={trip.origin}
          onChange={update('origin')}
        />
      </Field>
      <Field label="Destination">
        <input
          required
          className={fieldClass}
          placeholder="Channahon, IL"
          value={trip.destination}
          onChange={update('destination')}
        />
      </Field>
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
      <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-white/10 bg-white/5 px-3 py-2.5 transition hover:bg-white/8 select-none">
        <span>
          <span className="block text-sm font-light text-white">Simulate a storm</span>
          <span className="block text-xs font-light text-white/40">Demo weather instead of the real forecast</span>
        </span>
        <input
          type="checkbox"
          role="switch"
          checked={trip.simulate}
          onChange={(e) => setTrip({ ...trip, simulate: e.target.checked })}
          className="peer sr-only"
        />
        <span className="relative h-5 w-9 shrink-0 rounded-full bg-white/15 transition peer-checked:bg-white/80 peer-focus-visible:ring-2 peer-focus-visible:ring-white/60 after:absolute after:top-0.5 after:left-0.5 after:size-4 after:rounded-full after:bg-white after:transition peer-checked:after:translate-x-4 peer-checked:after:bg-black" />
      </label>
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
