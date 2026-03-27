import { NavLink } from 'react-router-dom'
import Icon from './Icon'

const tabs = [
  { to: '/', icon: 'restaurant', label: 'Подобрать' },
  { to: '/history', icon: 'history', label: 'История' },
  { to: '/profile', icon: 'person', label: 'Профиль' },
]

export default function BottomNav() {
  return (
    <nav className="fixed bottom-0 left-0 right-0 z-50 flex justify-center pb-4 px-6">
      <div className="bg-surface/80 backdrop-blur-lg rounded-full w-full max-w-sm flex justify-around items-center py-2 px-2 shadow-elevated">
        {tabs.map(({ to, icon, label }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex flex-col items-center justify-center rounded-full px-6 py-2 transition-all duration-300 ${
                isActive
                  ? 'bg-primary text-on-primary'
                  : 'text-on-surface-variant hover:bg-surface-high'
              }`
            }
          >
            {({ isActive }) => (
              <>
                <Icon name={icon} filled={isActive} />
                <span className="text-[10px] font-semibold tracking-wider uppercase mt-0.5">
                  {label}
                </span>
              </>
            )}
          </NavLink>
        ))}
      </div>
    </nav>
  )
}
