import { useParams, useNavigate, useLocation } from 'react-router-dom'
import { useState, useEffect } from 'react'
import { getVenue } from '../api'

export default function VenueDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const location = useLocation()

  const cardData = location.state?.card
  const [venue, setVenue] = useState(cardData || null)
  const [loading, setLoading] = useState(!cardData)

  useEffect(() => {
    if (!cardData) {
      getVenue(id)
        .then(setVenue)
        .catch(() => {})
        .finally(() => setLoading(false))
    }
  }, [id])

  if (loading) {
    return (
      <div className="min-h-screen bg-surface">
        <div className="h-72 bg-surface-container-highest animate-pulse" />
        <div className="px-6 pt-6 space-y-4">
          <div className="h-8 bg-surface-container rounded animate-pulse w-2/3" />
          <div className="h-4 bg-surface-container rounded animate-pulse w-1/2" />
          <div className="h-24 bg-surface-container rounded-[1rem] animate-pulse" />
        </div>
      </div>
    )
  }

  if (!venue) {
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center px-6">
        <div className="text-center">
          <span className="material-symbols-outlined text-5xl text-on-surface-variant/40 block mb-4">restaurant_menu</span>
          <p className="text-on-surface-variant">Заведение не найдено</p>
          <button onClick={() => navigate(-1)} className="mt-4 px-6 py-3 bg-primary text-on-primary rounded-full font-semibold">
            Назад
          </button>
        </div>
      </div>
    )
  }

  const name = venue.name || ''
  const cuisineRaw = venue.cuisine || ''
  const cuisine = Array.isArray(cuisineRaw) ? cuisineRaw.join(', ') : cuisineRaw
  const eta = venue.eta_minutes ? `${venue.eta_minutes} мин` : (venue.eta || '')
  const avgCheckRaw = venue.avg_check || venue.avgCheck || ''
  const avgCheck = typeof avgCheckRaw === 'number' ? `~${avgCheckRaw} ₽` : avgCheckRaw
  const address = venue.address || ''
  const phone = venue.phone || ''
  const bullets = venue.fit_bullets || venue.bullets || []
  const menuOptions = venue.menu_options || venue.menuOptions || []
  const risk = venue.risk_note || venue.risk || null
  const photo = venue.photo || null
  const maps2gis = venue.url_2gis || venue.maps_url || null
  const mapsUrl = venue.url_yandex || null

  const recordIntent = () => {
    const intent = { venueId: venue.id, venueName: name, timestamp: Date.now() }
    localStorage.setItem('fc_pending_intent', JSON.stringify(intent))
  }

  return (
    <div className="min-h-screen bg-surface pb-32">
      {/* Hero photo */}
      <div className="relative h-72 w-full bg-gradient-to-br from-primary-fixed to-secondary-fixed">
        {photo && <img src={photo} alt={name} className="w-full h-full object-cover" />}
        {!photo && (
          <div className="absolute inset-0 flex items-center justify-center">
            <span className="material-symbols-outlined text-9xl text-primary/20">restaurant</span>
          </div>
        )}
        {/* Back button */}
        <button
          onClick={() => navigate(-1)}
          className="absolute top-4 left-4 p-2 bg-surface/80 backdrop-blur-md rounded-full"
        >
          <span className="material-symbols-outlined text-primary">arrow_back</span>
        </button>
        {/* Logo overlay */}
        <div className="absolute top-4 right-0 left-0 flex justify-center">
          <span className="font-headline font-bold text-xl text-primary bg-surface/80 backdrop-blur-sm px-4 py-1 rounded-full">
            Тур-де-Кафе
          </span>
        </div>
      </div>

      {/* Content sheet */}
      <div className="relative -mt-6 bg-surface rounded-t-[3rem] px-6 pt-8">
        {/* Venue header */}
        <div className="mb-6">
          <h1 className="font-headline text-4xl font-bold text-on-background leading-tight">{name}</h1>
          {cuisine && <p className="text-on-surface-variant text-lg mt-1 italic">{cuisine}</p>}
        </div>

        {/* Meta chips */}
        <div className="flex flex-wrap gap-2 mb-6">
          {eta && (
            <div className="flex items-center gap-1 bg-surface-container-low px-3 py-2 rounded-full text-sm text-on-surface-variant">
              <span className="material-symbols-outlined text-sm text-primary">directions_walk</span>
              {eta}
            </div>
          )}
          {avgCheck && (
            <div className="flex items-center gap-1 bg-surface-container-low px-3 py-2 rounded-full text-sm text-on-surface-variant">
              <span className="material-symbols-outlined text-sm text-primary">payments</span>
              {avgCheck}
            </div>
          )}
          {address && (
            <div className="flex items-center gap-1 bg-surface-container-low px-3 py-2 rounded-full text-sm text-on-surface-variant">
              <span className="material-symbols-outlined text-sm text-primary">location_on</span>
              {address}
            </div>
          )}
        </div>

        {/* Why this place */}
        {bullets.length > 0 && (
          <div className="bg-surface-container-low rounded-[1rem] p-5 mb-6">
            <h2 className="font-headline text-lg font-bold text-on-surface mb-3">Почему это подходит</h2>
            <ul className="space-y-2">
              {bullets.map((b, i) => (
                <li key={i} className="flex items-start gap-2 text-on-surface-variant text-sm">
                  <span className="material-symbols-outlined text-primary text-sm mt-0.5 flex-shrink-0">check_circle</span>
                  {b}
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Menu options */}
        {menuOptions.length > 0 && (
          <div className="mb-6">
            <h2 className="font-headline text-xl font-bold text-on-surface mb-4">Что заказать</h2>
            <div className="space-y-3">
              {menuOptions.map((opt, i) => (
                <div key={i} className="bg-surface-container-low rounded-[1rem] p-4 flex justify-between items-center">
                  <div>
                    <p className="font-bold text-on-surface">{opt.role_label || opt.name}</p>
                    {opt.items?.length > 0 && (
                      <p className="text-sm text-on-surface-variant">{opt.items.slice(0, 2).map(it => it.name).join(', ')}</p>
                    )}
                    {!opt.items && opt.note && <p className="text-sm text-on-surface-variant">{opt.note}</p>}
                  </div>
                  {(opt.total_price > 0 || opt.price) && (
                    <span className="font-bold text-primary text-lg">{opt.total_price || opt.price} ₽</span>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Risk */}
        {risk && (
          <div className="bg-error-container/40 px-4 py-3 rounded-[1rem] mb-6 flex items-start gap-2">
            <span className="material-symbols-outlined text-error flex-shrink-0">warning</span>
            <p className="text-sm text-on-error-container">{risk}</p>
          </div>
        )}

        {/* CTA buttons */}
        <div className="space-y-3 mb-6">
          {maps2gis && (
            <a
              href={maps2gis}
              target="_blank"
              rel="noopener noreferrer"
              onClick={recordIntent}
              className="w-full py-4 bg-primary text-on-primary font-bold rounded-full flex items-center justify-center gap-3 shadow-[0_8px_32px_rgba(159,64,45,0.3)] active:scale-95 transition-transform"
            >
              <span className="material-symbols-outlined">map</span>
              Открыть в 2ГИС
            </a>
          )}
          {mapsUrl && (
            <a
              href={mapsUrl}
              target="_blank"
              rel="noopener noreferrer"
              onClick={recordIntent}
              className="w-full py-4 border-2 border-primary text-primary font-bold rounded-full flex items-center justify-center gap-3 active:scale-95 transition-transform"
            >
              <span className="material-symbols-outlined">travel_explore</span>
              Яндекс Карты
            </a>
          )}
          {phone && (
            <button
              onClick={() => window.location.href = `tel:${phone}`}
              className="w-full py-4 bg-surface-container-low text-on-surface font-bold rounded-full flex items-center justify-center gap-3 active:scale-95 transition-transform cursor-pointer"
            >
              <span className="material-symbols-outlined text-primary">call</span>
              Позвонить · {phone}
            </button>
          )}
        </div>

        {/* Feedback CTA */}
        <div className="bg-surface-container-low rounded-[1rem] p-5 text-center">
          <p className="text-on-surface-variant text-sm mb-3">Посетили это место?</p>
          <button
            onClick={() => navigate(`/feedback/${id}`, { state: { venueName: name } })}
            className="px-8 py-3 bg-secondary-container text-on-secondary-container font-bold rounded-full active:scale-95"
          >
            Оставить отзыв
          </button>
        </div>
      </div>
    </div>
  )
}
