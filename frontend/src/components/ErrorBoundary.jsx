import { Component } from 'react'

// If anything in the page throws while rendering, show a way back instead of a blank screen
export default class ErrorBoundary extends Component {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error) {
    console.error(error)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="grid h-full place-items-center p-6">
        <div className="glass max-w-sm rounded-2xl p-6 text-center">
          <p className="text-lg font-light">Something went wrong.</p>
          <p className="mt-1 text-sm font-light text-white/60">The page hit an unexpected problem.</p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-4 rounded-full bg-white px-5 py-2 text-sm font-medium text-black"
          >
            Reload
          </button>
        </div>
      </div>
    )
  }
}
