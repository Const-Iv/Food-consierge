import { useNavigate } from 'react-router-dom'
import { useState, useEffect } from 'react'
import BottomNav from '../components/BottomNav'
import Icon from '../components/Icon'
import { getRecommendations } from '../api'
import { quickScenarios } from '../data/mock'

const BADGE_BY_RELATIONSHIP = {
  familiar:  { icon: 'verified',     color: 'bg-secondary-container text-on-secondary-container' },
  regular:   { icon: 'favorite',     color: 'bg-secondary-container text-on-secondary-container' },
  new:       { icon: 'query_stats',  color: 'bg-tertiary-fixed text-on-tertiary-fixed-variant' },
  discovery: { icon: 'explore',      color: 'bg-primary-fixed text-on-primary-fixed-variant' },
}

function confidenceLabel(level) {
  return { high: '↑ Высокая', medium: '~ Средняя', low: '↓ Низкая' }[level] || ''
}

const DEFAULT_LAT = 58.6035
const DEFAULT_LON = 49.6668

function getSavedLocation() {
  try {
    const raw = localStorage.getItem('fc_location')
    if (raw) {
      const loc = JSON.parse(raw)
      if (loc.lat && loc.lon) return loc
    }
  } catch {}
  return null
}

export default function Home() {
  const navigate = useNavigate()
  const [cards, setCards] = useState([])
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [geoReady, setGeoReady] = useState(!!getSavedLocation())
  const [geoLoading, setGeoLoading] = useState(false)

  const loc = getSavedLocation()
  const lat = loc?.lat ?? DEFAULT_LAT
  const lon = loc?.lon ?? DEFAULT_LON

  useEffect(() => {
    getRecommendations({ query: 'поесть', lat, lon })
      .then((data) => setCards(data.cards || []))
      .catch(() => setCards([]))
      .finally(() => setLoading(false))
  }, [])

  function navigateWithFlow(queryText) {
    localStorage.setItem('fc_pending_query', queryText)
    const hasGeo = !!localStorage.getItem('fc_location')
    const hasTime = !!localStorage.getItem('fc_time_preference')

    if (!hasGeo) {
      navigate('/onboarding/geo', { state: { quickFlow: true } })
    } else if (!hasTime) {
      navigate('/onboarding/time', { state: { quickFlow: true } })
    } else {
      const savedLoc = getSavedLocation()
      navigate('/results', { state: { query: queryText, lat: savedLoc?.lat ?? DEFAULT_LAT, lon: savedLoc?.lon ?? DEFAULT_LON } })
    }
  }

  function handleSubmit(e) {
    e?.preventDefault()
    const text = query.trim()
    if (!text) return
    navigateWithFlow(text)
  }

  function handleGeolocate() {
    if (!navigator.geolocation) return
    setGeoLoading(true)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const loc = { lat: pos.coords.latitude, lon: pos.coords.longitude }
        localStorage.setItem('fc_location', JSON.stringify(loc))
        setGeoReady(true)
        setGeoLoading(false)
      },
      () => setGeoLoading(false),
      { enableHighAccuracy: true, timeout: 10000 }
    )
  }

  return (
    <div className="min-h-screen bg-surface pb-36">
      {/* TopAppBar */}
      <header className="bg-surface flex justify-between items-center w-full px-6 py-4 sticky top-0 z-50 shadow-[0_2px_8px_rgba(29,29,3,0.04)]">
        <button className="text-on-surface-variant hover:opacity-80 transition-opacity">
          <span className="material-symbols-outlined">menu</span>
        </button>
        <h1 className="font-headline font-bold text-2xl tracking-tight text-primary">Тур-де-Кафе</h1>
        <button
          onClick={() => navigate('/profile')}
          className="w-9 h-9 rounded-full bg-primary-container flex items-center justify-center hover:opacity-80 transition-opacity active:scale-95"
        >
          <span className="material-symbols-outlined text-on-primary-container text-lg">person</span>
        </button>
      </header>

      <main className="px-6 pt-4 max-w-md mx-auto">
        {/* Hero */}
        <section className="mb-6">
          <h2 className="font-headline text-4xl font-bold text-on-background mb-2">
            Где вы сейчас и что хотите?
          </h2>
          <p className="text-on-surface-variant text-base leading-relaxed">
            Ваш персональный консьерж найдёт идеальное место за мгновение
          </p>
        </section>

        {/* Geolocation button */}
        <section className="mb-5">
          <button
            onClick={handleGeolocate}
            disabled={geoLoading}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-full text-sm font-medium transition-all active:scale-95 ${
              geoReady
                ? 'bg-secondary-container text-on-secondary-container'
                : 'bg-surface-container-low text-on-surface-variant hover:bg-surface-container'
            }`}
          >
            <span className="material-symbols-outlined text-lg">
              {geoLoading ? 'sync' : 'my_location'}
            </span>
            {geoLoading
              ? 'Определяем...'
              : geoReady
                ? 'Геолокация определена'
                : 'Определить геолокацию'}
          </button>
        </section>

        {/* Free-text input */}
        <section className="mb-8">
          <form onSubmit={handleSubmit} className="relative">
            <textarea
              rows={3}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  handleSubmit()
                }
              }}
              placeholder="Хочу пообедать, не слишком дорого, без молочки..."
              className="w-full bg-surface-container-low text-on-surface rounded-2xl px-4 py-3 pr-14 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-primary/40 placeholder:text-on-surface-variant/60"
            />
            <button
              type="submit"
              className="absolute right-3 bottom-3 w-10 h-10 rounded-full bg-gradient-to-r from-primary to-primary-container text-on-primary flex items-center justify-center shadow-md hover:opacity-90 active:scale-90 transition-all"
            >
              <span className="material-symbols-outlined text-xl">arrow_forward</span>
            </button>
          </form>
        </section>

        {/* Quick chips */}
        {quickScenarios?.length > 0 && (
          <section className="mb-6 flex flex-wrap gap-2">
            {quickScenarios.map((label) => (
              <button
                key={label}
                onClick={() => navigateWithFlow(label)}
                className="px-4 py-2 rounded-full text-sm font-medium transition-all active:scale-95 bg-surface-container-low text-on-surface-variant hover:bg-surface-container"
              >
                {label}
              </button>
            ))}
          </section>
        )}

        {/* Loading skeletons */}
        {loading && (
          <div className="space-y-11">
            {[1, 2, 3].map((i) => (
              <div key={i} className="bg-surface-container-low rounded-[1rem] overflow-hidden shadow-[0_8px_32px_rgba(29,29,3,0.04)]">
                <div className="h-48 bg-surface-container-highest animate-pulse" />
                <div className="p-6 space-y-3">
                  <div className="h-6 bg-surface-container-highest rounded animate-pulse w-1/2" />
                  <div className="h-4 bg-surface-container rounded animate-pulse w-3/4" />
                  <div className="h-16 bg-surface-container rounded-[1rem] animate-pulse" />
                  <div className="h-12 bg-surface-container-highest rounded-full animate-pulse" />
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Cards */}
        {!loading && (
          <div className="space-y-11">
            {cards.map((card) => {
              const rel = card.relationship_type || 'new'
              const badge = BADGE_BY_RELATIONSHIP[rel] || BADGE_BY_RELATIONSHIP.new
              const etaText = card.eta_minutes ? `${card.eta_minutes} мин пешком` : ''
              const priceText = card.avg_check ? `~${card.avg_check} ₽` : ''

              return (
                <article
                  key={card.venue_id ?? card.name}
                  className="bg-surface-container-low rounded-[1rem] overflow-hidden flex flex-col shadow-[0_8px_32px_rgba(29,29,3,0.04)]"
                >
                  {/* Photo / placeholder */}
                  <div className="relative h-48 bg-gradient-to-br from-primary-fixed to-secondary-fixed overflow-hidden">
                    {card.photo
                      ? <img src={card.photo} alt={card.name} className="w-full h-full object-cover" />
                      : <div className="absolute inset-0 flex items-center justify-center">
                          <span className="material-symbols-outlined text-8xl text-primary/20">restaurant</span>
                        </div>
                    }
                    <div className="absolute top-4 left-4">
                      <span className={`${badge.color} text-[10px] font-bold uppercase tracking-widest px-3 py-1 rounded-full flex items-center gap-1`}>
                        <span className="material-symbols-outlined text-[14px]" style={{ fontVariationSettings: "'FILL' 1" }}>{badge.icon}</span>
                        {card.relationship_label || 'Место'}
                      </span>
                    </div>
                    {card.confidence_level === 'high' && (
                      <div className="absolute top-4 right-4">
                        <span className="bg-secondary-container text-on-secondary-container text-[10px] font-bold px-2 py-1 rounded-full">
                          {confidenceLabel(card.confidence_level)}
                        </span>
                      </div>
                    )}
                  </div>

                  <div className="p-6">
                    <div className="mb-3">
                      <h3 className="text-2xl font-bold text-on-surface">{card.name}</h3>
                      <p className="text-secondary font-semibold text-sm">
                        {[card.cuisine, etaText, priceText].filter(Boolean).join(' · ')}
                      </p>
                    </div>

                    {card.fit_explanation && (
                      <div className="bg-surface-container-highest/40 p-4 rounded-[1rem] mb-4 italic text-on-surface-variant text-sm leading-relaxed">
                        "{card.fit_explanation}"
                      </div>
                    )}

                    {/* Menu options */}
                    {card.menu_options?.length > 0 && (
                      <div className="space-y-3 mb-5">
                        {card.menu_options.slice(0, 2).map((opt, i) => (
                          <div key={i} className="bg-surface-container-low rounded-[1rem] p-3">
                            <div className="flex justify-between items-start">
                              <span className="font-medium text-on-surface text-sm">{opt.role_label}</span>
                              <span className="font-bold text-primary text-sm">{opt.total_price} ₽</span>
                            </div>
                            <div className="text-xs text-on-surface-variant mt-1">
                              {opt.items?.slice(0, 2).map(item => item.name).join(', ')}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {card.risk_note && (
                      <div className="bg-error-container/40 px-3 py-2 rounded-full text-xs text-on-error-container mb-4 flex items-center gap-1">
                        <span className="material-symbols-outlined text-xs">warning</span>
                        {card.risk_note}
                      </div>
                    )}

                    <div className="grid grid-cols-2 gap-3">
                      <button
                        onClick={() => navigate(`/venue/${card.venue_id}`, { state: { card } })}
                        className="py-4 bg-primary text-on-primary font-bold rounded-full text-center hover:opacity-90 active:scale-95 transition-all text-sm"
                      >
                        Подробнее
                      </button>
                      {(card.url_2gis || card.maps_url) && (
                        <a
                          href={card.url_2gis || card.maps_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="py-4 border-2 border-primary text-primary font-bold rounded-full text-center active:scale-95 text-sm flex items-center justify-center gap-1"
                        >
                          <span className="material-symbols-outlined text-sm">map</span>
                          Маршрут
                        </a>
                      )}
                    </div>
                  </div>
                </article>
              )
            })}

            {cards.length === 0 && (
              <div className="text-center py-12">
                <span className="material-symbols-outlined text-5xl text-on-surface-variant/40 block mb-4">search_off</span>
                <p className="text-on-surface-variant text-lg">Нет подходящих мест</p>
                <button
                  onClick={() => navigate('/clarifier')}
                  className="mt-4 px-8 py-4 bg-primary text-on-primary rounded-full font-bold"
                >
                  Настроить запрос
                </button>
              </div>
            )}

            {/* Personalize CTA */}
            <div className="pb-4">
              <button
                onClick={() => navigate('/clarifier')}
                className="w-full py-5 bg-gradient-to-r from-primary to-primary-container text-on-primary font-bold rounded-[1.5rem] shadow-[0_8px_32px_rgba(159,64,45,0.3)] active:scale-95 transition-transform flex items-center justify-center gap-3 text-lg"
              >
                <span>Персональный подбор</span>
                <span className="material-symbols-outlined">arrow_forward</span>
              </button>
            </div>
          </div>
        )}
      </main>

      <BottomNav />
    </div>
  )
}
