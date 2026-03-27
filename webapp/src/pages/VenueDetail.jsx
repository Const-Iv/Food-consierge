import { useParams, useNavigate, useLocation } from 'react-router-dom'
import { useState, useEffect } from 'react'
import Icon from '../components/Icon'
import { getVenue } from '../api'

export default function VenueDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const location = useLocation()

  // Card data may come from Results navigation state
  const cardData = location.state?.card
  const [venue, setVenue] = useState(cardData || null)
  const [apiVenue, setApiVenue] = useState(null)
  const [loading, setLoading] = useState(!cardData)

  useEffect(() => {
    getVenue(id).then(setApiVenue).catch(() => {})
    if (!cardData) {
      getVenue(id)
        .then((v) => setVenue(v))
        .catch(() => {})
        .finally(() => setLoading(false))
    }
  }, [id])

  if (loading) {
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center">
        <div className="animate-pulse text-on-surface-variant">Загрузка...</div>
      </div>
    )
  }

  if (!venue) return <div className="p-6">Заведение не найдено</div>

  const name = venue.name || ''
  const cuisineRaw = venue.cuisine || ''
  const cuisine = Array.isArray(cuisineRaw) ? cuisineRaw.join(', ') : cuisineRaw
  const eta = venue.eta || ''
  const avgCheckRaw = venue.avg_check || venue.avgCheck || venue.avg_check || ''
  const avgCheck = typeof avgCheckRaw === 'number' ? `~${avgCheckRaw}₽` : avgCheckRaw
  const address = venue.address || apiVenue?.address || ''
  const phone = venue.phone || apiVenue?.phone || ''
  const bullets = venue.bullets || []
  const menuOptions = venue.menu_options || venue.menuOptions || []
  const extraDishes = venue.extra_dishes || venue.extraDishes || null
  const risk = venue.risk || null
  const photo = venue.photo || null

  return (
    <div className="min-h-screen bg-surface pb-28">
      {/* Hero photo */}
      {photo && (
        <div className="relative h-72 w-full">
          <img src={photo} alt={name} className="w-full h-full object-cover" />
          <button
            onClick={() => navigate(-1)}
            className="absolute top-4 left-4 p-2 bg-surface/80 backdrop-blur-md rounded-full"
          >
            <Icon name="arrow_back" className="text-primary" />
          </button>
        </div>
      )}

      <div className={`px-6 ${photo ? '-mt-6 relative' : 'pt-6'}`}>
        <div className={photo ? 'bg-surface rounded-t-3xl pt-6 px-2' : ''}>
          {!photo && (
            <button onClick={() => navigate(-1)} className="mb-4 p-2 -ml-2 hover:bg-surface-high rounded-full">
              <Icon name="arrow_back" className="text-primary" />
            </button>
          )}

          <h1 className="font-headline text-3xl font-bold mb-1">{name}</h1>
          <p className="text-on-surface-variant mb-4">{cuisine}</p>

          <div className="flex gap-4 mb-6 text-sm text-on-surface-variant">
            {eta && (
              <div className="flex items-center gap-1">
                <Icon name="directions_walk" className="text-lg text-primary" />
                {eta}
              </div>
            )}
            {avgCheck && (
              <div className="flex items-center gap-1">
                <Icon name="payments" className="text-lg text-primary" />
                {avgCheck}
              </div>
            )}
          </div>

          {address && <p className="text-sm text-on-surface-variant mb-1">{address}</p>}
          {phone && <p className="text-sm text-on-surface-variant mb-6">{phone}</p>}

          {/* Why chosen */}
          {bullets.length > 0 && (
            <section className="mb-8">
              <h2 className="font-headline text-xl mb-4">Почему выбрали</h2>
              <div className="space-y-3">
                {bullets.map((bullet, i) => (
                  <div key={i} className="flex items-start gap-3">
                    <Icon name="check_circle" className="text-primary text-lg mt-0.5" />
                    <span className="text-sm">{bullet}</span>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Menu options */}
          {menuOptions.length > 0 && (
            <section className="mb-8">
              <h2 className="font-headline text-xl mb-4">
                {menuOptions.length} {menuOptions.length === 1 ? 'набор' : 'набора'}
              </h2>
              <div className="grid grid-cols-2 gap-3">
                {menuOptions.map((option, i) => (
                  <div key={i} className="bg-surface-low rounded-2xl p-4 shadow-ambient">
                    <h3 className="font-semibold text-sm mb-1">{option.name}</h3>
                    <p className="text-primary font-bold text-lg mb-3">{option.total}₽</p>
                    <div className="space-y-2 mb-3">
                      {option.dishes.map((dish, j) => (
                        <div key={j} className="text-xs text-on-surface-variant">
                          {dish.name} — {dish.price}₽
                        </div>
                      ))}
                    </div>
                    {option.kcal && (
                      <p className="text-xs text-on-surface-variant/70">{option.protein} · {option.kcal}</p>
                    )}
                    <button className="w-full mt-3 py-2 bg-primary text-on-primary rounded-xl text-sm font-semibold">
                      Выбрать
                    </button>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Extra dishes */}
          {extraDishes && extraDishes.length > 0 && (
            <section className="mb-8">
              <h2 className="font-headline text-xl mb-4">Ещё подходит</h2>
              <div className="space-y-3">
                {extraDishes.map((dish, i) => (
                  <div key={i} className="flex justify-between items-center text-sm">
                    <span>{dish.name}</span>
                    <span className="font-semibold text-on-surface-variant">{dish.price}₽</span>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Risk */}
          {risk && (
            <section className="mb-8 bg-error-container/50 rounded-2xl p-4">
              <div className="flex items-start gap-3">
                <Icon name="warning" className="text-on-error-container text-lg mt-0.5" />
                <p className="text-sm text-on-error-container">{risk}</p>
              </div>
            </section>
          )}
        </div>
      </div>

      {/* Sticky bottom bar */}
      <div className="fixed bottom-0 left-0 right-0 max-w-md mx-auto p-4 bg-surface/80 backdrop-blur-xl shadow-elevated z-50">
        <div className="flex gap-3">
          <button className="flex-1 py-4 bg-primary text-on-primary rounded-2xl font-semibold flex items-center justify-center gap-2">
            <Icon name="directions" className="text-xl" />
            Маршрут
          </button>
          {phone && (
            <a
              href={`tel:${phone}`}
              className="flex-1 py-4 border-2 border-primary text-primary rounded-2xl font-semibold flex items-center justify-center gap-2"
            >
              <Icon name="call" className="text-xl" />
              Позвонить
            </a>
          )}
        </div>
      </div>
    </div>
  )
}
