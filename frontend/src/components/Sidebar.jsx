import BackendStatus from './BackendStatus'
import TripForm from './TripForm'

export default function Sidebar({ trip, onSubmit }) {
  return (
    <aside className="glass absolute top-4 bottom-4 left-4 z-10 flex w-[380px] max-w-[calc(100vw-2rem)] flex-col gap-5 overflow-y-auto rounded-3xl p-5">
      <header>
        <div className="flex items-center justify-between">
          <p className="text-xs font-light uppercase tracking-[0.2em] text-accent">Spotter</p>
          <BackendStatus />
        </div>
        <h1 className="mt-1 text-2xl font-light tracking-tight">Weather-Aware Routing</h1>
      </header>

      <TripForm onSubmit={onSubmit} />

      <section className="flex-1">
        <h2 className="mb-2 text-xs font-light uppercase tracking-wider text-white/40">
          Route options
        </h2>
        <div className="rounded-2xl border border-dashed border-white/10 p-4 text-sm font-light text-white/50">
          {trip
            ? `Trip captured: ${trip.origin} to ${trip.destination}, ${trip.loadLb.toLocaleString()} lb. Routing is not connected yet.`
            : 'Enter a trip to compare three routes by weather risk and travel time.'}
        </div>
      </section>
    </aside>
  )
}
