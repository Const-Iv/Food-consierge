import { useEffect, useState, useRef } from 'react'
import { getVenue, getVenueEvents, getSubscriptions, subscribeVenue, unsubscribeVenue, submitVisitSurvey, trackEvent, generateCombos, type VenueEvent, type DeliverySource } from '../api/client'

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
  confidence_level: string | null
  rating_2gis: number | null
  rating_yandex: number | null
  description: string | null
  relationship_label: string | null
  phone: string | null
  url_2gis: string | null
  url_yandex: string | null
  maps_url: string | null
  photo: string | null
  service_formats?: string[]
  delivery_sources?: DeliverySource[]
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
  currentQuery?: string
  onBack: () => void
  onOpenFeedback?: (venueName: string) => void
}

export default function VenueDetail({ venueId, card, currentQuery = '', onBack, onOpenFeedback }: VenueDetailProps) {
  const [venue, setVenue] = useState<VenueData | null>(null)
  const [loading, setLoading] = useState(true)
  const [venueEvents, setVenueEvents] = useState<VenueEvent[]>([])
  const [subscribed, setSubscribed] = useState(false)
  const [menuOptions, setMenuOptions] = useState<VenueCard['menu_options']>(card?.menu_options ?? [])
  const [combosLoading, setCombosLoading] = useState(false)
  const [refineText, setRefineText] = useState('')
  const [showRefine, setShowRefine] = useState(false)
  const deliverySectionRef = useRef<HTMLDivElement>(null)
  const [showSurvey, setShowSurvey] = useState(false)
  const [surveyRating, setSurveyRating] = useState<number | null>(null)
  const [surveyDone, setSurveyDone] = useState(false)
  const [descExpanded, setDescExpanded] = useState(false)

  useEffect(() => {
    getVenue(venueId)
      .then((data: VenueData) => setVenue(data))
      .catch(() => setVenue(null))
      .finally(() => setLoading(false))
    getVenueEvents(venueId).then(setVenueEvents).catch(() => {})
    getSubscriptions().then(ids => setSubscribed(ids.includes(venueId))).catch(() => {})
  }, [venueId])

  const handleLoadCombos = async (query: string) => {
    if (!query.trim()) return
    setCombosLoading(true)
    try {
      const data = await generateCombos(venueId, query)
      if (data.menu_options?.length) setMenuOptions(data.menu_options)
    } catch { /* keep existing */ }
    finally { setCombosLoading(false) }
    setShowRefine(false)
    setRefineText('')
    trackEvent('venue_combos_refreshed', { venue_id: venueId, query })
  }

  const handleSubscribe = async () => {
    if (subscribed) {
      await unsubscribeVenue(venueId)
      setSubscribed(false)
      trackEvent('venue_unsubscribed', { venue_id: venueId })
    } else {
      await subscribeVenue(venueId)
      setSubscribed(true)
      trackEvent('venue_subscribed', { venue_id: venueId })
    }
  }

  const handleSurveySubmit = async (visited: boolean) => {
    await submitVisitSurvey({ venue_id: venueId, venue_name: name, visited, rating: surveyRating })
    setSurveyDone(true)
    trackEvent('visit_survey_submitted', { venue_id: venueId, visited, rating: surveyRating })
    setTimeout(() => setShowSurvey(false), 1500)
  }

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
  // menuOptions is managed as state (can be refreshed via "Ещё комбо")
  const riskNote = card?.risk_note || venue?.risk_notes || null
  const scoreRaw = card?.total_score
  const score = scoreRaw ? Math.round(scoreRaw * 100) : null
  const rating2gis = card?.rating_2gis || null
  const ratingYandex = card?.rating_yandex || null
  const description = card?.description || null
const serviceFormats = card?.service_formats || []
  const deliverySources = card?.delivery_sources || []
  const hasDelivery = serviceFormats.includes('delivery') && deliverySources.length > 0

  if (loading && !card) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-[#180F0B]">
        <div className="animate-spin w-10 h-10 border-2 border-[#C0392B] border-t-transparent rounded-full" />
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#180F0B] pb-24">
      {/* Fixed Top AppBar */}
      <header className="fixed top-0 w-full z-50 flex justify-between items-center px-5 h-16 bg-[#201612]/80 backdrop-blur-xl border-b border-white/5">
        <button
          onClick={onBack}
          className="text-[#ababab] hover:text-[#C0392B] transition-colors active:scale-95"
        >
          <span className="material-symbols-outlined">arrow_back</span>
        </button>
        <span className="font-['Manrope'] text-lg font-bold text-white truncate mx-4">{name}</span>
        <div className="flex items-center gap-2">
          <button
            onClick={handleSubscribe}
            className={`transition-colors active:scale-95 ${subscribed ? 'text-[#C0392B]' : 'text-[#ababab] hover:text-[#C0392B]'}`}
            title={subscribed ? 'Отписаться от уведомлений' : 'Подписаться на события'}
          >
            <span className="material-symbols-outlined ms-fill">{subscribed ? 'notifications' : 'notifications_none'}</span>
          </button>
          {onOpenFeedback && (
            <button
              onClick={() => onOpenFeedback(name)}
              className="text-[#ababab] hover:text-[#C0392B] transition-colors active:scale-95"
            >
              <span className="material-symbols-outlined">rate_review</span>
            </button>
          )}
        </div>
      </header>

      <main className="pt-16">
        <div className="pt-4" />

        {/* Info Card */}
        <section className="px-5 mt-4">
          <div className="bg-[#131313] rounded-xl p-5">
            <h1 className="font-['Manrope'] text-3xl font-extrabold text-white mb-1 leading-tight">{name}</h1>
            {cuisine && (
              <p className="text-[#ababab] font-medium tracking-wide mb-4">{cuisine}</p>
            )}

            {/* Stats row */}
            {(etaMinutes || avgCheck || rating2gis || ratingYandex || score) && (
              <div className="flex justify-around items-center mb-4 pb-4 border-b border-[#262626]">
                {etaMinutes && (
                  <div className="flex flex-col items-center gap-1">
                    <span className="material-symbols-outlined text-[#C0392B]">timer</span>
                    <span className="text-xs font-bold uppercase tracking-wider text-[#ababab]">{etaMinutes} мин</span>
                  </div>
                )}
                {avgCheck && (
                  <div className="flex flex-col items-center gap-1">
                    <span className="material-symbols-outlined text-[#C0392B]">account_balance_wallet</span>
                    <span className="text-xs font-bold uppercase tracking-wider text-[#ababab]">~{avgCheck}₽</span>
                  </div>
                )}
                {(rating2gis || ratingYandex) && (
                  <div className="flex flex-col items-center gap-1">
                    <span className="material-symbols-outlined text-[#C0392B] ms-fill">star</span>
                    <span className="text-xs font-bold uppercase tracking-wider text-[#ababab]">
                      {[rating2gis && `2ГИС ${rating2gis}`, ratingYandex && `Яндекс ${ratingYandex}`].filter(Boolean).join(' · ')}
                    </span>
                  </div>
                )}
                {score && (
                  <div className="flex flex-col items-center gap-1">
                    <span className="material-symbols-outlined text-[#C0392B] ms-fill">verified</span>
                    <span className="text-xs font-bold uppercase tracking-wider text-[#ababab]">{score}%</span>
                  </div>
                )}
              </div>
            )}

            {/* Address & phone */}
            <div className="space-y-2">
              {address && (
                <div className="flex items-start gap-2">
                  <span className="material-symbols-outlined text-[#C0392B] text-base mt-0.5 shrink-0">location_on</span>
                  <p className="text-sm text-[#ababab] leading-snug">{address}</p>
                </div>
              )}
              {phone && (
                <div className="flex items-center gap-2">
                  <span className="material-symbols-outlined text-[#C0392B] text-base shrink-0">call</span>
                  <p className="text-sm text-[#ababab]">{phone}</p>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Description — collapsible */}
        {description && (
          <section className="px-5 mt-5">
            <button
              onClick={() => setDescExpanded(!descExpanded)}
              style={{ background: 'none', border: 'none', padding: 0, width: '100%', textAlign: 'left', cursor: 'pointer' }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                <h2 className="font-['Manrope'] text-xs font-bold uppercase tracking-widest text-[#ababab]">О заведении</h2>
                <span className="material-symbols-outlined text-[#ababab]" style={{ fontSize: 18 }}>
                  {descExpanded ? 'expand_less' : 'expand_more'}
                </span>
              </div>
              <p style={{
                color: '#aaa',
                fontSize: 13,
                lineHeight: 1.5,
                whiteSpace: 'pre-line',
                overflow: 'hidden',
                display: '-webkit-box',
                WebkitLineClamp: descExpanded ? 9999 : 2,
                WebkitBoxOrient: 'vertical',
                margin: 0,
              }}>
                {description}
              </p>
            </button>
          </section>
        )}

        {/* Service formats & delivery sources */}
        {serviceFormats.length > 0 && (
          <section className="px-5 mt-7" ref={deliverySectionRef}>
            <h2 className="font-['Manrope'] text-xs font-bold uppercase tracking-widest text-[#ababab] mb-3">Способы получения</h2>
            <div className="flex gap-2 mb-3">
              {serviceFormats.includes('dine_in') && (
                <div className="flex items-center gap-1.5 px-3 py-2 rounded-lg border bg-[#C0392B]/10 border-[#C0392B]/40 text-[#C0392B]">
                  <span className="material-symbols-outlined" style={{ fontSize: 18 }}>restaurant</span>
                  <span className="font-['Inter'] text-xs font-medium">В зале</span>
                </div>
              )}
              {serviceFormats.includes('takeaway') && (
                <div className="flex items-center gap-1.5 px-3 py-2 rounded-lg border bg-[#C0392B]/10 border-[#C0392B]/40 text-[#C0392B]">
                  <span className="material-symbols-outlined" style={{ fontSize: 18 }}>takeout_dining</span>
                  <span className="font-['Inter'] text-xs font-medium">С собой</span>
                </div>
              )}
              {serviceFormats.includes('delivery') && (
                <div className="flex items-center gap-1.5 px-3 py-2 rounded-lg border bg-[#C0392B]/10 border-[#C0392B]/40 text-[#C0392B]">
                  <span className="material-symbols-outlined" style={{ fontSize: 18 }}>delivery_dining</span>
                  <span className="font-['Inter'] text-xs font-medium">Доставка</span>
                </div>
              )}
            </div>
            {hasDelivery && (
              <div className="space-y-2">
                {deliverySources.map((src, i) => {
                  const iconMap: Record<string, string> = { own: 'storefront', chibbis: 'local_shipping', yandex_eda: 'moped' }
                  const labelMap: Record<string, string> = { own: 'Свой сайт', chibbis: 'Chibbis', yandex_eda: 'Яндекс Еда' }
                  return (
                    <a
                      key={i}
                      href={src.url || '#'}
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={(e) => {
                        if (!src.url) e.preventDefault()
                        trackEvent('delivery_source_clicked', { venue_id: venueId, source_type: src.type })
                      }}
                      className="flex items-center gap-3 bg-[#1a1a1a] rounded-lg p-3 border border-transparent hover:border-[#C0392B]/20 transition-colors"
                    >
                      <span className="material-symbols-outlined text-[#C0392B] shrink-0" style={{ fontSize: 20 }}>
                        {iconMap[src.type] || 'local_shipping'}
                      </span>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-white">{labelMap[src.type] || src.type}</p>
                        {src.note && <p className="text-xs text-[#ababab] mt-0.5">{src.note}</p>}
                      </div>
                      {src.url && (
                        <span className="material-symbols-outlined text-[#ababab] shrink-0" style={{ fontSize: 18 }}>arrow_forward</span>
                      )}
                    </a>
                  )
                })}
              </div>
            )}
          </section>
        )}

        {/* Why Chosen */}
        {fitBullets.length > 0 && (
          <section className="px-5 mt-7">
            <h2 className="font-['Manrope'] text-2xl font-bold text-white mb-4">Почему выбрали</h2>
            <ul className="space-y-3">
              {fitBullets.map((bullet, i) => (
                <li key={i} className="flex items-start gap-3">
                  <div className="bg-[#C0392B]/10 border border-[#C0392B]/30 rounded p-1 mt-0.5 shrink-0">
                    <span className="material-symbols-outlined text-[#C0392B] text-base ms-fill">check</span>
                  </div>
                  <p className="text-[15px] leading-relaxed text-[#ababab]">{bullet}</p>
                </li>
              ))}
            </ul>
          </section>
        )}

        {/* Menu Options */}
        {menuOptions.length > 0 && (
          <section className="px-5 mt-8">
            <h2 className="font-['Manrope'] text-2xl font-bold text-white mb-4">
              {menuOptions.length > 1 ? `${menuOptions.length} варианта заказа` : 'Вариант заказа'}
            </h2>
            <div className="grid grid-cols-2 gap-3">
              {menuOptions.map((opt, i) => (
                <div
                  key={i}
                  className={`relative rounded-xl p-4 flex flex-col justify-between ${
                    i === 1
                      ? 'bg-[#C0392B]/5 border border-[#C0392B]/30'
                      : 'bg-[#201f1f]'
                  }`}
                >
                  {i === 1 && (
                    <div className="absolute -top-2.5 left-3 bg-[#C0392B] text-white px-2.5 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider">
                      Рекомендуется
                    </div>
                  )}
                  <div>
                    <h3 className="font-['Manrope'] font-bold text-[#C0392B] text-sm mb-3">
                      {opt.role_label} — {opt.total_price}₽
                    </h3>
                    <div className="space-y-2">
                      {opt.items.map((item, j) => (
                        <div key={j}>
                          <p className="text-sm font-medium text-white">{item.name}</p>
                          <p className="text-xs text-[#ababab]">{item.price}₽</p>
                        </div>
                      ))}
                    </div>
                  </div>
                  <button
                    className="mt-3 w-full py-2 bg-[#C0392B] text-white rounded-lg text-xs font-bold uppercase tracking-widest active:scale-95 transition-transform"
                    onClick={() => {
                      trackEvent('menu_option_selected', { venue_id: venueId, role: opt.role, total_price: opt.total_price })
                      const url = ctaUrl || mapsUrl
                      if (url) window.open(url, '_blank', 'noopener,noreferrer')
                    }}
                  >
                    Выбрать
                  </button>
                </div>
              ))}
            </div>

            {/* Refresh combos */}
            <div className="mt-4 space-y-2">
              {showRefine ? (
                <div className="flex gap-2">
                  <input
                    autoFocus
                    value={refineText}
                    onChange={e => setRefineText(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && handleLoadCombos(refineText)}
                    placeholder="Уточни запрос…"
                    className="flex-1 bg-[#262626] border border-[#333] rounded-xl px-4 py-3 text-white text-sm placeholder-[#666] outline-none focus:border-[#C0392B]/50"
                  />
                  <button
                    onClick={() => handleLoadCombos(refineText)}
                    disabled={combosLoading || !refineText.trim()}
                    className="px-4 py-3 bg-[#C0392B] text-white rounded-xl text-sm font-bold disabled:opacity-40 active:scale-95 transition-all"
                  >
                    {combosLoading ? '…' : <span className="material-symbols-outlined text-base">send</span>}
                  </button>
                  <button onClick={() => setShowRefine(false)} className="px-3 py-3 text-[#ababab] hover:text-white transition-colors">
                    <span className="material-symbols-outlined text-base">close</span>
                  </button>
                </div>
              ) : (
                <div className="flex gap-2">
                  <button
                    onClick={() => handleLoadCombos(currentQuery || 'посоветуй что поесть')}
                    disabled={combosLoading}
                    className="flex-1 py-3 rounded-xl border border-[#333] bg-[#201f1f] text-[#ababab] text-sm font-medium flex items-center justify-center gap-1.5 active:scale-[0.98] transition-all disabled:opacity-40"
                  >
                    {combosLoading
                      ? <><div className="animate-spin w-4 h-4 border-2 border-[#ababab] border-t-transparent rounded-full" /> Подбираю…</>
                      : <><span className="material-symbols-outlined text-base">refresh</span> Ещё комбо</>
                    }
                  </button>
                  <button
                    onClick={() => setShowRefine(true)}
                    className="py-3 px-4 rounded-xl border border-[#333] bg-[#201f1f] text-[#ababab] text-sm font-medium flex items-center gap-1.5 active:scale-[0.98] transition-all"
                  >
                    <span className="material-symbols-outlined text-base">edit</span>
                    Уточнить
                  </button>
                </div>
              )}
            </div>
          </section>
        )}

        {/* Risk note */}
        {riskNote && (
          <section className="px-5 mt-5">
            <div className="bg-red-900/20 border border-red-500/20 rounded-xl p-4 flex items-center gap-3">
              <span className="material-symbols-outlined text-red-400 shrink-0">info</span>
              <p className="text-sm font-medium text-red-400 leading-tight">{riskNote}</p>
            </div>
          </section>
        )}

        {/* Venue events */}
        {venueEvents.length > 0 && (
          <section className="px-5 mt-8">
            <h2 className="font-['Manrope'] text-2xl font-bold text-white mb-4">
              <span className="material-symbols-outlined align-middle mr-2 text-[#C0392B]" style={{ fontSize: 24 }}>event</span>
              События и акции
            </h2>
            <div className="space-y-2">
              {venueEvents.slice(0, 5).map(ev => {
                const typeColors: Record<string, string> = { event: '#C0392B', promo: '#fbbf24', discount: '#34d399', lunch: '#38bdf8', regular: '#a78bfa' }
                const typeLabels: Record<string, string> = { event: 'Мероприятие', promo: 'Акция', discount: 'Скидка', lunch: 'Ланч', regular: 'Постоянно' }
                const color = typeColors[ev.type] || '#ababab'
                return (
                  <div key={ev.id} className="flex gap-3 bg-[#201f1f] rounded-xl p-3" style={{ borderLeft: `3px solid ${color}` }}>
                    {ev.image_url && (
                      <img src={ev.image_url} alt="" className="w-14 h-14 rounded-lg object-cover shrink-0"
                        onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }} />
                    )}
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 mb-0.5">
                        <span className="text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded"
                          style={{ background: color + '22', color }}>{typeLabels[ev.type]}</span>
                        {ev.event_time && <span className="text-[#ababab] text-xs">{ev.event_time}</span>}
                      </div>
                      <p className="text-sm text-[#ababab] font-medium leading-tight line-clamp-2">{ev.title}</p>
                      {ev.price && <span className="text-xs text-[#ababab] mt-0.5">{ev.price}{/^\d+$/.test(ev.price) ? ' ₽' : ''}</span>}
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
            <h2 className="font-['Manrope'] text-2xl font-bold text-white mb-4">Меню</h2>
            <DishList dishes={venue.dishes} />
          </section>
        )}

        {/* "I visited" trigger */}
        <div className="px-5 mt-8 mb-2 flex justify-center">
          <button
            onClick={() => { setSurveyDone(false); setSurveyRating(null); setShowSurvey(true) }}
            className="flex items-center gap-1.5 text-xs text-[#ababab] hover:text-[#C0392B] transition-colors"
          >
            <span className="material-symbols-outlined" style={{ fontSize: 16 }}>check_circle</span>
            Я здесь побывал
          </button>
        </div>
      </main>

      {/* Visit survey modal */}
      {showSurvey && (
        <div className="fixed inset-0 z-50 flex items-end" onClick={() => setShowSurvey(false)}>
          <div
            className="w-full bg-[#131313] rounded-t-2xl p-6 pb-10 border-t border-white/10"
            onClick={e => e.stopPropagation()}
          >
            {surveyDone ? (
              <div className="flex flex-col items-center gap-3 py-4">
                <span className="material-symbols-outlined text-[#C0392B] ms-fill" style={{ fontSize: 48 }}>check_circle</span>
                <p className="text-white font-semibold">Спасибо!</p>
              </div>
            ) : (
              <>
                <p className="text-white font-['Manrope'] font-bold text-lg mb-1">Вы посетили?</p>
                <p className="text-[#ababab] text-sm mb-5">{name}</p>
                <div className="flex justify-center gap-2 mb-6">
                  {[1, 2, 3, 4, 5].map(n => (
                    <button
                      key={n}
                      onClick={() => setSurveyRating(surveyRating === n ? null : n)}
                      className={`text-3xl transition-transform active:scale-90 ${surveyRating && surveyRating >= n ? 'opacity-100' : 'opacity-30'}`}
                    >
                      ⭐
                    </button>
                  ))}
                </div>
                <div className="flex gap-3">
                  <button
                    onClick={() => handleSurveySubmit(true)}
                    className="flex-1 bg-[#C0392B] text-white py-3.5 rounded-full font-bold text-sm active:scale-95 transition-transform"
                  >
                    Да, был
                  </button>
                  <button
                    onClick={() => handleSurveySubmit(false)}
                    className="flex-1 bg-[#201f1f] border border-[#262626] text-[#ababab] py-3.5 rounded-full font-bold text-sm active:scale-95 transition-transform"
                  >
                    Не дошёл
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Fixed bottom actions */}
      <div className="fixed bottom-0 left-0 w-full z-40">
        <div className="bg-[#201612]/80 backdrop-blur-xl border-t border-white/5 px-5 py-4 flex gap-3">
          {mapsUrl ? (
            <a
              href={mapsUrl}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => trackEvent('primary_cta_clicked', { venue_id: venueId, cta_type: 'maps' })}
              className="flex-1 bg-[#C0392B] text-white py-4 rounded-full flex items-center justify-center gap-2 font-bold tracking-wide active:scale-95 transition-transform"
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
              className="flex-1 bg-[#C0392B] text-white py-4 rounded-full flex items-center justify-center gap-2 font-bold tracking-wide active:scale-95 transition-transform"
            >
              <span className="material-symbols-outlined">open_in_new</span>
              {ctaType === 'booking' ? 'Забронировать' : 'Открыть'}
            </a>
          ) : null}
          {phone && (
            <a
              href={`tel:${phone.replace(/[^\d+]/g, '')}`}
              onClick={() => {
                trackEvent('phone_clicked', { venue_id: venueId })
              }}
              className="flex-1 bg-[#201f1f] border border-[#262626] text-[#ababab] py-4 rounded-full flex items-center justify-center gap-2 font-bold tracking-wide active:scale-95 transition-transform"
            >
              <span className="material-symbols-outlined">call</span>
              Позвонить
            </a>
          )}
          {hasDelivery && (
            <button
              onClick={() => {
                trackEvent('order_cta_clicked', { venue_id: venueId })
                if (deliverySources.length === 1 && deliverySources[0].url) {
                  window.open(deliverySources[0].url, '_blank')
                } else {
                  deliverySectionRef.current?.scrollIntoView({ behavior: 'smooth' })
                }
              }}
              className="flex-1 bg-[#201f1f] border border-[#262626] text-[#ababab] py-4 rounded-full flex items-center justify-center gap-2 font-bold tracking-wide active:scale-95 transition-transform"
            >
              <span className="material-symbols-outlined">shopping_bag</span>
              Заказать
            </button>
          )}
        </div>
        <div className="h-8 bg-[#180F0B]" />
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
        <div key={cat} className="bg-[#201f1f] rounded-xl overflow-hidden">
          <button
            onClick={() => toggle(cat)}
            className="w-full flex justify-between items-center px-5 py-4 font-semibold text-white"
          >
            <span>{cat} ({items.length})</span>
            <span className="material-symbols-outlined text-[#ababab]">
              {expanded.has(cat) ? 'expand_less' : 'expand_more'}
            </span>
          </button>
          {expanded.has(cat) && (
            <div className="px-4 pb-4 space-y-2">
              {items.map(dish => (
                <div key={dish.id} className="bg-[#131313] rounded-lg p-3">
                  <div className="flex justify-between items-start">
                    <span className="font-medium text-sm text-[#ababab]">{dish.name}</span>
                    {dish.price != null && (
                      <span className="text-sm text-[#C0392B] font-semibold ml-2 shrink-0">{dish.price}₽</span>
                    )}
                  </div>
                  {dish.description && (
                    <p className="text-xs text-[#ababab] mt-1">{dish.description}</p>
                  )}
                  {(dish.kcal != null || dish.protein != null) && (
                    <div className="flex gap-3 text-xs text-[#ababab] mt-1">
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
