export default function CheckpointToggle({ checked, onChange }) {
  return (
    <label className="glass flex cursor-pointer items-center gap-3 rounded-full px-4 py-2 text-xs font-light text-white/70 select-none">
      Checkpoints
      <input
        type="checkbox"
        role="switch"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="peer sr-only"
      />
      <span className="relative h-5 w-9 rounded-full bg-white/15 transition peer-checked:bg-white/80 peer-focus-visible:ring-2 peer-focus-visible:ring-white/60 after:absolute after:top-0.5 after:left-0.5 after:size-4 after:rounded-full after:bg-white after:transition peer-checked:after:translate-x-4 peer-checked:after:bg-black" />
    </label>
  )
}
