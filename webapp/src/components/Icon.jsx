export default function Icon({ name, filled, className = '' }) {
  return (
    <span className={`${filled ? 'material-symbols-filled' : 'material-symbols-outlined'} ${className}`}>
      {name}
    </span>
  )
}
