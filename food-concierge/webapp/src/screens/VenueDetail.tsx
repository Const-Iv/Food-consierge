import { useEffect, useState } from 'react'
import { getVenue, getVenueEvents, trackEvent, type VenueEvent } from '../api/client'

interface MenuItem {
  name: string
  price: number
}

interface MenuOption {
  role: string
  role_label: string
  items: MenuItem[]
  total_price: number
}

interface VenueCard {
  venue_id: number
  name: string
  address: string | null
  cuisine: string | null
  avg_check: number | null
  distance_km: number | null
  eta_minutes: number | null
  total_score: number | null
  fit_explanation: string | null
  fit_bullets: string[]
  menu_options: MenuOption[]
  risk_note: string | null
  phone: string | null
  url_2gis: string | null
  url_yandex: string | null
  maps_url: string | null
  photo: string | null
}

interface Dish {
  id: number
  name: string
  category: string | null
  price: number | null
  kcal: number | null
  protein: number | null
  fat: number | null
  carbs: number | null
  allergens: string | null
  description: string | null
}

interface VenueData {
  id: number
  name: string
  address: string | null
  phone: string | null
  cuisine: string | null
  avg_check: number | null
  eta_minutes: number | null
  cta_type: string | null
  cta_url: string | null
  fit_explanation?: string
  risk_notes?: string
  tags?: string
  dishes: Dish[]
}

interface VenueDetailProps {
  venueId: number
  card?: VenueCard
  onBack: () => void
  onOpenFeedback?: (venueName: string) => void
}

export default function VenueDetail({ venueId, card, onBack, onOpenFeedback }: VenueDetailProps) {
  const [venue, setVenue] = useState<VenueData | null>(null)
  const [loading, setLoading] = useState(true)
  const [venueEvents, setVenueEvents] = useState<VenueEvent[]>([])

  useEffect(() => {
    getVenue(venueId)
      .then((data: VenueData) => setVenue(data))
      .catch(() => setVenue(null))
      .finally(() => setLoading(false))
    getVenueEvents(venueId).then(setVenueEvents).catch(() => {})
  }, [venueId])

  const name = card?.name || venue?.name || ''
  const phone = card?.phone || venue?.phone || null
  const address = card?.address || venue?.address || null
  const cuisine = card?.cuisine || venue?.cuisine || null
  const avgCheck = card?.avg_check || venue?.avg_check || null
  const etaMinutes = card?.eta_minutes || venue?.eta_minutes || null
  const mapsUrl = card?.maps_url || null
  const ctaUrl = venue?.cta_url || card?.url_2gis || null
  const ctaType = venue?.cta_type || null
  const fitBullets = card?.fit_bullets || []
  const menuOptions = card?.menu_options || []
  const riskNote = card?.risk_note || venue?.risk_notes || null
  const scoreRaw = card?.total_score
  const score = scoreRaw ? Math.round(scoreRaw * 100) : null
  const photo = card?.photo || null

  if (loading && !card) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-[#181210]">
        <div className="animate-spin w-10 h-10 border-2 border-[#e6c097] border-t-transparent rounded-full" />
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#181210] pb-32">
      {/* Fixed Top AppBar */}
      <header className="fixed top-0 w-full z-50 flex justify-between items-center px-5 h-16 glass-nav border-b border-[#4f453c]/30">
        <button
          onClick={onBack}
          className="text-[#9b8f83] hover:text-[#e6c097] transition-colors active:scale-95"
        >
          <span className="material-symbols-outlined">arrow_back</span>
        </button>
        <span className="font-['Noto_Serif'] text-lg font-bold text-[#e6c097] truncate mx-4">{name}</span>
        {onOpenFeedback ? (
          <button
            onClick={() => onOpenFeedback(name)}
            className="text-[#9b8f83] hover:text-[#e6c097] transition-colors active:scale-95"
          >
            <span className="material-symbols-outlined">rate_review</span>
          </button>
        ) : (
          <div className="w-8" />
        )}
      </header>

      <main className="pt-16">
        {/* Hero */}
        {photo ? (
          <section className="w-full h-[300px] relative overflow-hidden">
            <img src={photo} alt={name} className="w-full h-full object-cover" />
            <div className="absolute inset-0 bg-gradient-to-t from-[#181210] via-[#181210]/20 to-transparent" />
            {score && (
              <div className="absolute top-4 left-4 px-3 py-1.5 bg-[#832b1b]/80 backdrop-blur-md border border-[#ffb4a5]/20 text-[#ffb4a5] rounded text-xs font-bold uppercase tracking-wider flex items-center gap-1.5">
                <span className="material-symbols-outlined text-sm ms-fill">stars</span>
                Совпадение {score}%
              </div>
            )}
          </section>
        ) : (
          <div className="pt-4" />
        )}

        {/* Info Card */}
        <section className="px-5 mt-4">
          <div className="bg-[#251e1c] rounded-xl p-5">
            <h1 className="font-['Noto_Serif'] text-3xl font-bold text-[#e6c097] mb-1 leading-tight">{name}</h1>
            {cuisine && (
              <p className="text-[#9b8f83] font-medium tracking-wide mb-4">{cuisine}</p>
            )}

            {/* Stats row */}
            {(etaMinutes || avgCheck || score) && (
              <div className="flex justify-around items-center mb-4 pb-4 border-b border-[#4f453c]/30">
                {etaMinutes && (
                  <div className="flex flex-col items-center gap-1">
                    <span className="material-symbols-outlined text-[#e6c097]">timer</span>
                    <span className="text-xs font-bold uppercase tracking-wider text-[#9b8f83]">{etaMinutes} мин</span>
                  </div>
                )}
                {avgCheck && (
                  <div className="flex flex-col items-center gap-1">
                    <span className="material-symbols-outlined text-[#e6c097]">account_balance_wallet</span>
                    <span className="text-xs font-bold uppercase tracking-wider text-[#9b8f83]">~{avgCheck}₽</span>
                  </div>
                )}
                {score && (
                  <div className="flex flex-col items-center gap-1">
                    <span className="material-symbols-outlined text-[#e6c097] ms-fill">verified</span>
                    <span className="text-xs font-bold uppercase tracking-wider text-[#9b8f83]">{score}%</span>
                  </div>
                )}
              </div>
            )}

            {/* Address & phone */}
            <div className="space-y-2">
              {address && (
                <div className="flex items-start gap-2">
                  <span className="material-symbols-outlined text-[#e6c097] text-base mt-0.5 shrink-0">location_on</span>
                  <p className="text-sm text-[#d2c4b8] leading-snug">{address}</p>
                </div>
              )}
              {phone && (
                <div className="flex items-center gap-2">
                  <span className="material-symbols-outlined text-[#e6c097] text-base shrink-0">call</span>
                  <p className="text-sm text-[#d2c4b8]">{phone}</p>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Why Chosen */}
        {fitBullets.length > 0 && (
          <section className="px-5 mt-7">
            <h2 className="font-['Noto_Serif'] text-2xl font-bold text-[#ede0dc] mb-4">Почему выбрали</h2>
            <ul className="space-y-3">
              {fitBullets.map((bullet, i) => (
                <li key={i} className="flex items-start gap-3">
                  <div className="bg-[#2b1700]/60 border border-[#e6c097]/40 rounded p-1 mt-0.5 shrink-0">
                    <span className="material-symbols-outlined text-[#e6c097] text-base ms-fill">check</span>
                  </div>
                  <p className="text-[15px] leading-relaxed text-[#d2c4b8]">{bullet}</p>
                </li>
              ))}
            </ul>
          </section>
        )}

        {/* Menu Options */}
        {menuOptions.length > 0 && (
          <section className="px-5 mt-8">
            <h2 className="font-['Noto_Serif'] text-2xl font-bold text-[#ede0dc] mb-4">
              {menuOptions.length > 1 ? `${menuOptions.length} варианта заказа` : 'Вариант заказа'}
            </h2>
            <div className="grid grid-cols-2 gap-3">
              {menuOptions.map((opt, i) => (
                <div
                  key={i}
                  className={`relative rounded-xl p-4 flex flex-col justify-between ${
                    i === 1
                      ? 'bg-[#2b1700]/60 border border-[#e6c097]/30'
                      : 'bg-[#251e1c]'
                  }`}
                >
                  {i === 1 && (
                    <div className="absolute -top-2.5 left-3 bg-[#e6c097] text-[#432b0e] px-2.5 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider">
                      Рекомендуется
                    </div>
                  )}
                  <div>
                    <h3 className="font-['Noto_Serif'] font-bold text-[#e6c097] text-sm mb-3">
                      {opt.role_label} — {opt.total_price}₽
                    </h3>
                    <div className="space-y-2">
                      {opt.items.map((item, j) => (
                        <div key={j}>
                          <p className="text-sm font-medium text-[#ede0dc]">{item.name}</p>
                          <p className="text-xs text-[#9b8f83]">{item.price}₽</p>
                        </div>
                      ))}
                    </div>
                  </div>
                  <button className="mt-3 w-full py-2 bg-[#e6c097] text-[#432b0e] rounded-lg text-xs font-bold uppercase tracking-widest active:scale-95 transition-transform">
                    Выбрать
                  </button>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Risk note */}
        {riskNote && (
          <section className="px-5 mt-5">
            <div className="bg-[#832b1b]/30 border border-[#ffb4a5]/20 rounded-xl p-4 flex items-center gap-3">
              <span className="material-symbols-outlined text-[#ffb4a5] shrink-0">info</span>
              <p className="text-sm font-medium text-[#ffb4a5] leading-tight">{riskNote}</p>
            </div>
          </section>
        )}

        {/* Venue events */}
        {venueEvents.length > 0 && (
          <section className="px-5 mt-8">
            <h2 className="font-['Noto_Serif'] text-2xl font-bold text-[#ede0dc] mb-4">
              <span className="material-symbols-outlined align-middle mr-2 text-[#e6c097]" style={{ fontSize: 24 }}>event</span>
              События и акции
            </h2>
            <div className="space-y-2">
              {venueEvents.slice(0, 5).map(ev => {
                const typeColors: Record<string, string> = { event: '#e6c097', promo: '#fbbf24', discount: '#34d399', lunch: '#38bdf8', regular: '#a78bfa' }
                const typeLabels: Record<string, string> = { event: 'Мероприятие', promo: 'Акция', discount: 'Скидка', lunch: 'Ланч', regular: 'Постоянно' }
                const color = typeColors[ev.type] || '#9b8f83'
                return (
                  <div key={ev.id} className="flex gap-3 bg-[#251e1c] rounded-xl p-3" style={{ borderLeft: `3px solid ${color}` }}>
                    {ev.image_url && (
                      <img src={ev.image_url} alt="" className="w-14 h-14 rounded-lg object-cover shrink-0"
                        onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }} />
                    )}
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 mb-0.5">
                        <span className="text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded"
                          style={{ background: color + '22', color }}>{typeLabels[ev.type]}</span>
                        {ev.event_time && <span className="text-[#9b8f83] text-xs">{ev.event_time}</span>}
                      </div>
                      <p className="text-sm text-[#d2c4b8] font-medium leading-tight line-clamp-2">{ev.title}</p>
                      {ev.price && <span className="text-xs text-[#9b8f83] mt-0.5">{ev.price}{/^\d+$/.test(ev.price) ? ' ₽' : ''}</span>}
                    </div>
                  </div>
                )
              })}
            </div>
          </section>
        )}

        {/* Full menu (from API) */}
        {venue && venue.dishes && venue.dishes.length > 0 && (
          <section className="px-5 mt-8">
            <h2 className="font-['Noto_Serif'] text-2xl font-bold text-[#ede0dc] mb-4">Меню</h2>
            <DishList dishes={venue.dishes} />
          </section>
        )}
      </main>

      {/* Fixed bottom actions */}
      <div className="fixed bottom-0 left-0 w-full z-40">
        <div className="glass-nav border-t border-[#4f453c]/30 px-5 py-4 flex gap-3">
          {mapsUrl ? (
            <a
              href={mapsUrl}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => trackEvent('primary_cta_clicked', { venue_id: venueId, cta_type: 'maps' })}
              className="flex-1 bg-[#e6c097] text-[#432b0e] py-4 rounded-xl flex items-center justify-center gap-2 font-bold tracking-wide active:scale-95 transition-transform"
            >
              <span className="material-symbols-outlined">directions</span>
              Маршрут
            </a>
          ) : ctaUrl ? (
            <a
              href={ctaUrl}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => trackEvent('primary_cta_clicked', { venue_id: venueId, cta_type: ctaType === 'booking' ? 'booking' : 'open' })}
              className="flex-1 bg-[#e6c097] text-[#432b0e] py-4 rounded-xl flex items-center justify-center gap-2 font-bold tracking-wide active:scale-95 transition-transform"
            >
              <span className="material-symbols-outlined">open_in_new</span>
              {ctaType === 'booking' ? 'Забронировать' : 'Открыть'}
            </a>
          ) : null}
          {phone && (
            <a
              href={`tel:${phone.replace(/[^\d+]/g, '')}`}
              onClick={(e) => {
                e.preventDefault()
                trackEvent('phone_clicked', { venue_id: venueId })
                window.open(`tel:${phone.replace(/[^\d+]/g, '')}`, '_self')
              }}
              className="flex-1 bg-[#3b3331] border border-[#4f453c] text-[#d2c4b8] py-4 rounded-xl flex items-center justify-center gap-2 font-bold tracking-wide active:scale-95 transition-transform"
            >
              <span className="material-symbols-outlined">call</span>
              Позвонить
            </a>
          )}
        </div>
        <div className="h-8 bg-[#181210]" />
      </div>
    </div>
  )
}

function DishList({ dishes }: { dishes: Dish[] }) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set())

  const categories = new Map<string, Dish[]>()
  for (const dish of dishes) {
    const cat = dish.category || 'Меню'
    if (!categories.has(cat)) categories.set(cat, [])
    categories.get(cat)!.push(dish)
  }

  const toggle = (cat: string) => {
    setExpanded(prev => {
      const next = new Set(prev)
      if (next.has(cat)) next.delete(cat)
      else next.add(cat)
      return next
    })
  }

  return (
    <div className="space-y-2">
      {[...categories.entries()].map(([cat, items]) => (
        <div key={cat} className="bg-[#251e1c] rounded-xl overflow-hidden">
          <button
            onClick={() => toggle(cat)}
            className="w-full flex justify-between items-center px-5 py-4 font-semibold text-[#ede0dc]"
          >
            <span>{cat} ({items.length})</span>
            <span className="material-symbols-outlined text-[#9b8f83]">
              {expanded.has(cat) ? 'expand_less' : 'expand_more'}
            </span>
          </button>
          {expanded.has(cat) && (
            <div className="px-4 pb-4 space-y-2">
              {items.map(dish => (
                <div key={dish.id} className="bg-[#201a18] rounded-lg p-3">
                  <div className="flex justify-between items-start">
                    <span className="font-medium text-sm text-[#d2c4b8]">{dish.name}</span>
                    {dish.price != null && (
                      <span className="text-sm text-[#e6c097] font-semibold ml-2 shrink-0">{dish.price}₽</span>
                    )}
                  </div>
                  {dish.description && (
                    <p className="text-xs text-[#9b8f83] mt-1">{dish.description}</p>
                  )}
                  {(dish.kcal != null || dish.protein != null) && (
                    <div className="flex gap-3 text-xs text-[#9b8f83] mt-1">
                      {dish.kcal != null && <span>{dish.kcal} ккал</span>}
                      {dish.protein != null && <span>Б {dish.protein}г</span>}
                      {dish.fat != null && <span>Ж {dish.fat}г</span>}
                      {dish.carbs != null && <span>У {dish.carbs}г</span>}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  )
}
