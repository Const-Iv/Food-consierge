import { useNavigate } from 'react-router-dom'
import Icon from './Icon'

export default function VenueCard({ venue }) {
  const navigate = useNavigate()
  const { id, name, cuisine, eta, avg_check, avgCheck, badge, why_fits, whyFits, menu_options, menuOptions, photo } = venue

  const check = avg_check || avgCheck || ''
  const fits = why_fits || whyFits || ''
  const options = menu_options || menuOptions || []

  const badgeBg = badge?.type === 'new'
    ? 'bg-surface-highest text-on-surface-variant'
    : 'bg-secondary-container text-on-secondary-container'

  return (
    <article
      className="bg-surface-low rounded-2xl overflow-hidden shadow-ambient cursor-pointer"
      onClick={() => navigate(`/venue/${id}`)}
    >
      {photo && (
        <div className="relative h-48 w-full">
          <img src={photo} alt={name} className="w-full h-full object-cover" />
          {badge && (
            <div className={`absolute top-4 left-4 px-3 py-1 rounded-full text-xs font-bold shadow-sm ${badgeBg}`}>
              {badge.label} · {badge.confidence}%
            </div>
          )}
        </div>
      )}

      <div className="p-5">
        {!photo && badge && (
          <div className={`inline-block px-3 py-1 rounded-full text-[10px] font-bold uppercase tracking-wider mb-3 ${badgeBg}`}>
            {badge.label} · {badge.confidence}%
          </div>
        )}

        <div className="flex justify-between items-start mb-2">
          <div>
            <h2 className="font-headline text-xl font-bold">{name}</h2>
            <p className="text-on-surface-variant text-sm mt-0.5">
              {cuisine} · {eta} · {check}
            </p>
          </div>
          <Icon name="favorite" className="text-on-surface-variant/40" />
        </div>

        {fits && (
          <p className="italic text-primary-container text-sm mb-4">"{fits}"</p>
        )}

        <div className="space-y-3 mb-5">
          {options[0]?.dishes?.map((dish, i) => (
            <div key={i} className="flex justify-between items-center text-sm">
              <span>{dish.name}</span>
              <span className="font-semibold text-on-surface-variant">{dish.price}₽</span>
            </div>
          ))}
        </div>

        <button
          className="w-full py-3 bg-gradient-to-r from-primary to-primary-container text-on-primary rounded-xl font-semibold flex items-center justify-center gap-2 hover:opacity-90 transition-opacity"
          onClick={(e) => { e.stopPropagation(); navigate(`/venue/${id}`) }}
        >
          <Icon name="directions" className="text-xl" />
          Маршрут
        </button>
      </div>
    </article>
  )
}
