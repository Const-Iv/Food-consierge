import { NavLink } from 'react-router-dom'
import Icon from './Icon'

const tabs = [
  { to: '/', icon: 'restaurant_menu', label: 'Консьерж' },
  { to: '/concierge', icon: 'edit_note', label: 'Заказы' },
  { to: '/profile', icon: 'person', label: 'Профиль' },
]

export default function BottomNav() {
  return (
    <nav className="fixed bottom-0 left-0 right-0 z-50 flex justify-around items-center px-8 pb-8 pt-4 bg-[#fefccf]/80 backdrop-blur-xl shadow-[0_-8px_32px_rgba(29,29,3,0.06)] rounded-t-[3rem]">
      {tabs.map(({ to, icon, label }) => (
        <NavLink
          key={to}
          to={to}
          end={to === '/'}
          className={({ isActive }) =>
            `flex flex-col items-center justify-center rounded-full px-5 py-2 transition-all duration-300 active:scale-90 ${
              isActive
                ? 'bg-primary text-on-primary'
                : 'text-primary/60 hover:bg-primary/10'
            }`
          }
        >
          {({ isActive }) => (
            <>
              <Icon name={icon} filled={isActive} />
              <span className="font-label text-[11px] uppercase tracking-widest font-semibold mt-1">
                {label}
              </span>
            </>
          )}
        </NavLink>
      ))}
    </nav>
  )
}
