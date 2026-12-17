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
    departure: '',
    loadLb: '',
    simulate: false,
  })

  const update = (field) => (e) => setTrip({ ...trip, [field]: e.target.value })

  const handleSubmit = (e) => {
    e.preventDefault()
    onSubmit({ ...trip, loadLb: Number(trip.loadLb) })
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
        <Field label="Departure">
          <input
            required
            type="datetime-local"
            className={fieldClass}
            value={trip.departure}
            onChange={update('departure')}
          />
        </Field>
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
      </div>
      <label className="flex cursor-pointer items-center gap-2.5 text-xs font-light text-white/50">
        <input
          type="checkbox"
          checked={trip.simulate}
          onChange={(e) => setTrip({ ...trip, simulate: e.target.checked })}
          className="size-3.5 accent-accent"
        />
        Simulate a storm (demo)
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
