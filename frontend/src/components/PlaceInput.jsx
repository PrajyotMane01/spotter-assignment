import { useEffect, useRef, useState } from 'react'
import { fetchPlaces } from '../api'

const MIN_CHARS = 3
const DEBOUNCE_MS = 300

// "Joliet, IL, United States" shows as "Joliet, IL" with the rest dimmed
function splitLabel(label) {
  const parts = label.split(',')
  return [parts.slice(0, 2).join(','), parts.slice(2).join(',').trim()]
}

// Text box that suggests places as you type. Picking one reports the place, so
// the map can mark it and the search can use its exact position.
export default function PlaceInput({ value, placeholder, className, onType, onPick }) {
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const timer = useRef(null)
  const request = useRef(null)

  useEffect(
    () => () => {
      clearTimeout(timer.current)
      request.current?.abort()
    },
    [],
  )

  const search = (text) => {
    clearTimeout(timer.current)
    request.current?.abort()
    if (text.trim().length < MIN_CHARS) {
      setItems([])
      setOpen(false)
      return
    }
    timer.current = setTimeout(async () => {
      const controller = new AbortController()
      request.current = controller
      try {
        const places = await fetchPlaces(text.trim(), controller.signal)
        setItems(places)
        setActive(-1)
        setOpen(places.length > 0)
      } catch {
        // Suggestions are a convenience; typing a full place still works
      }
    }, DEBOUNCE_MS)
  }

  const pick = (place) => {
    clearTimeout(timer.current)
    request.current?.abort()
    setOpen(false)
    setItems([])
    onPick(place)
  }

  const handleKeyDown = (e) => {
    if (!open) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((active + 1) % items.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((active - 1 + items.length) % items.length)
    } else if (e.key === 'Enter' && active >= 0) {
      e.preventDefault()
      pick(items[active])
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div className="relative">
      <input
        required
        className={className}
        placeholder={placeholder}
        value={value}
        autoComplete="off"
        role="combobox"
        aria-expanded={open}
        aria-autocomplete="list"
        onChange={(e) => {
          onType(e.target.value)
          search(e.target.value)
        }}
        onKeyDown={handleKeyDown}
        onBlur={() => setOpen(false)}
        onFocus={() => items.length > 0 && setOpen(true)}
      />
      {open && (
        <ul
          role="listbox"
          className="absolute top-full right-0 left-0 z-30 mt-1 overflow-hidden rounded-xl border border-white/10 bg-[#141a18]/95 py-1 shadow-2xl backdrop-blur-xl"
        >
          {items.map((place, i) => {
            const [main, rest] = splitLabel(place.label)
            return (
              <li
                key={`${place.lng},${place.lat}`}
                role="option"
                aria-selected={i === active}
                // mousedown, not click, so the input does not lose focus first
                onMouseDown={(e) => {
                  e.preventDefault()
                  pick(place)
                }}
                onMouseEnter={() => setActive(i)}
                className={`cursor-pointer px-3 py-2 text-sm font-light ${i === active ? 'bg-white/10' : ''}`}
              >
                <span className="text-white">{main}</span>
                {rest && <span className="ml-1.5 text-xs text-white/40">{rest}</span>}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
