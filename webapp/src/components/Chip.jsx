export default function Chip({ label, selected, onClick, variant = 'default' }) {
  const base = 'px-4 py-2.5 rounded-full text-sm font-medium transition-all cursor-pointer select-none'

  const variants = {
    default: selected
      ? 'bg-primary-container text-on-primary shadow-ambient font-semibold'
      : 'bg-surface-high text-on-surface-variant hover:bg-surface-mid',
    context: 'bg-secondary-container text-on-secondary-container font-semibold text-xs px-3 py-1',
  }

  return (
    <button className={`${base} ${variants[variant]}`} onClick={onClick}>
      {label}
    </button>
  )
}
