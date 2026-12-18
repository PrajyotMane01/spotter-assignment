import { useState } from 'react'
import BackendStatus from './BackendStatus'
import RouteCard from './RouteCard'
import TripForm from './TripForm'

export default function Sidebar({ loading, updating, delay, error, result, selectedId, simulate, onSelect, onSubmit, onPick }) {
  // After a successful search the form folds into a one-line trip summary
  const [editing, setEditing] = useState(true)
  const search = async (trip) => {
    if (await onSubmit(trip)) setEditing(false)
  }

  return (
    <aside className="glass relative z-20 flex flex-col gap-5 rounded-3xl p-5 md:absolute md:top-4 md:bottom-4 md:left-4 md:z-10 md:w-[380px] md:overflow-y-auto md:no-scrollbar">
      <header>
        <div className="flex items-center justify-between">
          <p className="text-xs font-light uppercase tracking-[0.2em] text-accent">Spotter</p>
          <BackendStatus />
        </div>
        <h1 className="mt-1 text-2xl font-light tracking-tight">Weather-Aware Routing</h1>
      </header>

      <TripForm
        loading={loading}
        collapsed={Boolean(result) && !editing}
        simulate={simulate}
        onPick={onPick}
        onSubmit={search}
        onEdit={() => setEditing(true)}
      />

      <section className="flex-1">
        <h2 className="mb-2 text-xs font-light uppercase tracking-wider text-white/40">
          Route options
        </h2>
        {error && (
          <p role="alert" className="rounded-2xl border border-risk-severe/40 bg-risk-severe/10 p-4 text-sm font-light text-white/80">
            {error}
          </p>
        )}
        {!error && !result && (
          <div className="rounded-2xl border border-dashed border-white/10 p-4 text-sm font-light text-white/50">
            {loading
              ? 'Finding truck routes...'
              : 'Enter a trip to compare three routes by weather risk and travel time.'}
          </div>
        )}
        {!error && result && (
          <div className={`space-y-3 transition-opacity ${loading || updating ? 'opacity-50' : ''}`}>
            <p className="text-sm font-light text-white/60">
              {result.origin.label.split(',').slice(0, 2).join(',')} to{' '}
              {result.destination.label.split(',').slice(0, 2).join(',')}
            </p>
            {delay > 0 && (
              <p className="text-xs font-light text-white/40">
                Leaving {delay} hour{delay === 1 ? '' : 's'} after the planned departure.
              </p>
            )}
            {result.simulated && (
              <p className="text-xs font-light text-white/40">
                Simulated storm. This is demo weather, not a real forecast.
              </p>
            )}
            <p className="rounded-2xl bg-white/6 p-3 text-sm font-light text-white/70">
              <span className="font-normal text-white">
                Route {result.recommended_id + 1} recommended.
              </span>{' '}
              {result.recommendation_reason}
            </p>
            {result.routes.map((route) => (
              <RouteCard
                key={route.id}
                route={route}
                recommended={route.id === result.recommended_id}
                selected={route.id === selectedId}
                onSelect={onSelect}
              />
            ))}
          </div>
        )}
      </section>
    </aside>
  )
}
