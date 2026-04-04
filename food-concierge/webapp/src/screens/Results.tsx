import { useRef, useEffect, useState } from 'react'
import { trackEvent, type DeliverySource } from '../api/client'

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
  rating_2gis: number | null
  rating_yandex: number | null
  relationship_type: string | null
  relationship_label: string | null
  description: string | null
  total_score: number | null
  fit_explanation: string | null
  fit_bullets: string[]
  menu_options: MenuOption[]
  risk_note: string | null
  confidence_level: string | null
  phone: string | null
  url_2gis: string | null
  url_yandex: string | null
  maps_url: string | null
  photo: string | null
  service_formats?: string[]
  delivery_sources?: DeliverySource[]
}

interface ResultsProps {
  responseText: string
  venuesCount: number
  cards?: VenueCard[]
  primaryCount?: number
  venues?: Array<{ id?: number; name: string; address?: string; cuisine?: string }>
  onBack: () => void
  onOpenVenue?: (venueId: number, card?: VenueCard) => void
  onOpenFeedback?: (venueName: string) => void
  isGuest?: boolean
  onStartOnboarding?: () => void
}

function confidenceBadge(level: string | null): { label: string; cls: string } {
  switch (level) {
    case 'high': return { label: 'Отличный выбор', cls: 'bg-[#cefc20]/15 text-[#cefc20] border-[#cefc20]/20' }
    case 'medium': return { label: 'Хороший вариант', cls: 'bg-[#262626]/80 text-[#ababab] border-[#ababab]/20' }
    default: return { label: 'Новинка', cls: 'bg-[#131313]/80 text-[#ababab] border-[#ababab]/20' }
  }
}

function CardComponent({
  card,
  rank,
  onOpenVenue,
  onOpenFeedback,
}: {
  card: VenueCard
  rank: number
  onOpenVenue?: (venueId: number, card?: VenueCard) => void
  onOpenFeedback?: (venueName: string) => void
}) {
  const cardRef = useRef<HTMLElement>(null)

  useEffect(() => {
    const el = cardRef.current
    if (!el) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) {
          trackEvent('venue_card_opened', {
            venue_id: card.venue_id,
            venue_name: card.name,
            rank,
          })
          observer.disconnect()
        }
      },
      { threshold: 0.5 },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [card.venue_id, card.name, rank])

  const distanceLabel = card.distance_km != null
    ? card.distance_km < 1
      ? `${Math.round(card.distance_km * 1000)} м`
      : `${card.distance_km.toFixed(1)} км`
    : null

  const badge = confidenceBadge(card.confidence_level)
  const hasPhoto = !!card.photo

  const [menuExpanded, setMenuExpanded] = useState(false)

  // Determine first menu option to show as price preview
  const firstOption = card.menu_options?.[0]
  const priceItems = menuExpanded
    ? (firstOption?.items ?? [])
    : (firstOption?.items?.slice(0, 2) ?? [])
  const hasMoreItems = (firstOption?.items?.length ?? 0) > 2

  return (
    <article ref={cardRef} className="relative group">
      {/* Photo hero or placeholder */}
      <div className={`w-full overflow-hidden rounded-xl relative ${hasPhoto ? 'aspect-[4/5]' : 'bg-[#201f1f] h-48'}`}>
        {hasPhoto ? (
          <>
            <img
              src={card.photo!}
              alt={card.name}
              className="w-full h-full object-cover transition-transform duration-700 group-active:scale-105"
              onError={(e) => {
                const el = e.target as HTMLImageElement
                el.parentElement!.classList.remove('aspect-[4/5]')
                el.parentElement!.classList.add('h-48', 'bg-[#201f1f]')
                el.style.display = 'none'
              }}
            />
            {/* Gradient overlay */}
            <div className="absolute inset-0 bg-gradient-to-t from-black via-black/50 to-transparent" />
          </>
        ) : (
          <div className="w-full h-full flex items-center justify-center">
            <span className="material-symbols-outlined text-[#262626] text-5xl">restaurant</span>
          </div>
        )}

        {/* Confidence badge */}
        <div style={{ position: 'absolute', top: 16, left: 16, display: 'flex', gap: 6, alignItems: 'center' }}>
          <div className={`backdrop-blur-md px-3 py-1 rounded border text-[10px] font-bold uppercase tracking-wider ${badge.cls}`}>
            {badge.label}
          </div>
          {card.relationship_label && (
            <div style={{
              backdropFilter: 'blur(12px)',
              background: 'rgba(255,255,255,0.08)',
              border: '1px solid rgba(255,255,255,0.12)',
              color: '#ccc',
              fontSize: 10,
              fontWeight: 600,
              padding: '4px 8px',
              borderRadius: 4,
              letterSpacing: '0.02em',
            }}>
              {card.relationship_label}
            </div>
          )}
        </div>

        {/* Feedback button */}
        {onOpenFeedback && (
          <button
            onClick={() => onOpenFeedback(card.name)}
            className="absolute top-4 right-4 w-8 h-8 rounded bg-black/60 backdrop-blur-sm flex items-center justify-center text-[#ababab] hover:text-red-400 transition-colors"
          >
            <span className="material-symbols-outlined text-base">favorite_border</span>
          </button>
        )}

        {/* Name + distance overlay (when photo exists) */}
        {hasPhoto && (
          <div className="absolute bottom-5 left-4 right-4">
            <div className="flex items-end justify-between mb-2">
              <div style={{ minWidth: 0 }}>
                <h3 className="font-['Manrope'] text-3xl font-bold text-white leading-tight">{card.name}</h3>
                {card.description && !card.cuisine && (
                  <p style={{
                    color: '#888',
                    fontSize: 12,
                    lineHeight: 1.4,
                    marginTop: 2,
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}>
                    {card.description.split('\n')[0]}
                  </p>
                )}
              </div>
              {distanceLabel && (
                <div className="flex items-center gap-1 text-[#cefc20] shrink-0 ml-2">
                  <span className="material-symbols-outlined text-sm">schedule</span>
                  <span className="font-['Inter'] text-sm font-bold">{distanceLabel}</span>
                </div>
              )}
            </div>
            {card.fit_explanation && (
              <p className="text-[#ababab] text-sm leading-relaxed italic border-l-2 border-[#cefc20] pl-3 line-clamp-2">
                "{card.fit_explanation}"
              </p>
            )}
            {card.fit_bullets && card.fit_bullets.length > 0 && (
              <div className="flex flex-wrap gap-1.5 mt-2">
                {card.fit_bullets.slice(0, 3).map((b, i) => (
                  <span key={i} className="text-[10px] bg-white/10 text-white px-2 py-0.5 rounded-full backdrop-blur-sm">
                    {b}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Content below photo */}
      <div className="mt-4 space-y-3">
        {/* Name + meta (when no photo) */}
        {!hasPhoto && (
          <div>
            <div className="flex items-start justify-between">
              <h3 className="font-['Manrope'] text-2xl font-bold text-white">{card.name}</h3>
              {distanceLabel && (
                <span className="text-[#cefc20] text-sm font-bold shrink-0 ml-2">{distanceLabel}</span>
              )}
            </div>
            <p className="text-[#ababab] text-sm mt-0.5">
              {[card.cuisine, card.avg_check && `~${card.avg_check}₽`].filter(Boolean).join(' · ')}
            </p>
            {card.description && !card.cuisine && (
              <p style={{
                color: '#888',
                fontSize: 12,
                lineHeight: 1.4,
                marginTop: 2,
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}>
                {card.description.split('\n')[0]}
              </p>
            )}
            {card.fit_explanation && (
              <p className="text-[#ababab] text-sm mt-2 italic border-l-2 border-[#cefc20] pl-3">
                "{card.fit_explanation}"
              </p>
            )}
          </div>
        )}

        {/* Service format pills */}
        {card.service_formats && card.service_formats.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {card.service_formats.includes('dine_in') && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full border border-[#444] font-['Inter'] text-[11px] text-[#ababab]">
                🍽 В зале
              </span>
            )}
            {card.service_formats.includes('takeaway') && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full border border-[#444] font-['Inter'] text-[11px] text-[#ababab]">
                📦 С собой
              </span>
            )}
            {card.service_formats.includes('delivery') && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full border border-[#444] font-['Inter'] text-[11px] text-[#ababab]">
                🚗 Доставка
              </span>
            )}
          </div>
        )}

        {/* Price grid */}
        {priceItems.length > 0 && (
          <div>
            <div className="grid grid-cols-2 gap-2">
              {priceItems.map((item, j) => (
                <div key={j} className="bg-[#262626] p-3 rounded-lg border-l-2 border-[#cefc20]">
                  <p className="font-['Inter'] text-[10px] text-[#cefc20] uppercase tracking-wider mb-1 truncate">{item.name}</p>
                  <p className="text-lg font-bold text-white">{item.price} ₽</p>
                </div>
              ))}
            </div>
            {hasMoreItems && (
              <button
                onClick={() => {
                  const next = !menuExpanded
                  setMenuExpanded(next)
                  trackEvent('menu_option_expanded', {
                    venue_id: card.venue_id,
                    venue_name: card.name,
                    rank,
                    expanded: next,
                  })
                }}
                className="mt-2 w-full text-[#ababab] text-xs flex items-center justify-center gap-1 hover:text-[#cefc20] transition-colors"
              >
                <span className="material-symbols-outlined text-sm">
                  {menuExpanded ? 'expand_less' : 'expand_more'}
                </span>
                {menuExpanded ? 'Свернуть' : 'Показать ещё'}
              </button>
            )}
          </div>
        )}

        {/* Risk note */}
        {card.risk_note && (
          <div className="bg-[#262626] px-3 py-2.5 rounded-lg flex items-center gap-2">
            <span className="material-symbols-outlined text-red-400 text-base shrink-0">report_problem</span>
            <span className="text-[#ababab] text-xs font-medium uppercase tracking-wider">{card.risk_note}</span>
          </div>
        )}

        {/* Action buttons */}
        <div className="flex gap-2">
          {card.url_2gis && (
            <a
              href={card.url_2gis}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => trackEvent('primary_cta_clicked', { venue_id: card.venue_id, venue_name: card.name, cta: '2gis', rank })}
              className="flex-1 h-11 bg-[#201f1f] flex items-center justify-center border border-[#262626] hover:bg-[#cefc20] hover:text-[#506500] hover:border-[#cefc20] transition-colors rounded-lg"
            >
              <span className="font-['Inter'] text-[11px] font-bold uppercase tracking-widest text-white">2GIS</span>
            </a>
          )}
          {card.url_yandex && (
            <a
              href={card.url_yandex}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => trackEvent('primary_cta_clicked', { venue_id: card.venue_id, venue_name: card.name, cta: 'yandex', rank })}
              className="flex-1 h-11 bg-[#201f1f] flex items-center justify-center border border-[#262626] hover:bg-[#cefc20] hover:text-[#506500] hover:border-[#cefc20] transition-colors rounded-lg"
            >
              <span className="font-['Inter'] text-[11px] font-bold uppercase tracking-widest text-white">Яндекс</span>
            </a>
          )}
          {!card.url_2gis && !card.url_yandex && onOpenVenue && (
            <button
              onClick={() => {
                trackEvent('primary_cta_clicked', { venue_id: card.venue_id, venue_name: card.name, cta: 'detail', rank })
                onOpenVenue(card.venue_id, card)
              }}
              className="flex-1 h-11 bg-[#cefc20] text-[#506500] font-bold text-sm rounded-lg flex items-center justify-center gap-2 active:scale-95 transition-transform"
            >
              Подробнее
              <span className="material-symbols-outlined text-lg">arrow_forward</span>
            </button>
          )}
          {card.phone && (
            <a
              href={`tel:${card.phone.replace(/[^\d+]/g, '')}`}
              onClick={(e) => {
                e.preventDefault()
                trackEvent('phone_clicked', { venue_id: card.venue_id, venue_name: card.name, rank })
                window.open(`tel:${card.phone!.replace(/[^\d+]/g, '')}`, '_self')
              }}
              className="w-11 h-11 bg-red-900/60 text-red-400 flex items-center justify-center rounded-lg hover:bg-red-400 hover:text-red-950 transition-colors"
            >
              <span className="material-symbols-outlined text-lg">call</span>
            </a>
          )}
          {(card.url_2gis || card.url_yandex) && onOpenVenue && (
            <button
              onClick={() => onOpenVenue(card.venue_id, card)}
              className="w-11 h-11 bg-[#201f1f] border border-[#262626] text-[#ababab] flex items-center justify-center rounded-lg hover:bg-[#cefc20] hover:text-[#506500] hover:border-[#cefc20] transition-colors"
            >
              <span className="material-symbols-outlined text-lg">info</span>
            </button>
          )}
        </div>
      </div>
    </article>
  )
}

export default function Results({
  responseText,
  venuesCount,
  cards,
  primaryCount = 3,
  venues,
  onBack,
  onOpenVenue,
  onOpenFeedback,
  isGuest,
  onStartOnboarding,
}: ResultsProps) {
  const hasCards = cards && cards.length > 0
  const hasMore = hasCards && cards.length > primaryCount
  const [showAll, setShowAll] = useState(false)
  const visibleCards = hasCards ? (showAll ? cards : cards.slice(0, primaryCount)) : []
  const [bannerDismissed, setBannerDismissed] = useState(false)
  const bannerTracked = useRef(false)

  const showBanner = isGuest && !bannerDismissed
  useEffect(() => {
    if (showBanner && !bannerTracked.current) {
      trackEvent('soft_conversion_shown')
      bannerTracked.current = true
    }
  }, [showBanner])

  return (
    <div className="min-h-screen bg-[#0e0e0e]">
      {/* Header */}
      <header className="fixed top-0 w-full z-40 flex items-center justify-between px-5 h-16 bg-neutral-900/70 backdrop-blur-xl border-b border-white/5">
        <button
          onClick={onBack}
          className="p-2 text-[#ababab] hover:text-[#cefc20] transition-colors"
        >
          <span className="material-symbols-outlined">arrow_back</span>
        </button>
        <div className="text-center">
          <h1 className="font-['Manrope'] font-bold text-lg text-white leading-tight">
            {venuesCount > 0 ? `${venuesCount} вариант${venuesCount === 1 ? '' : venuesCount < 5 ? 'а' : 'ов'}` : 'Результаты'}
          </h1>
          <p className="text-[#ababab] text-[11px] uppercase tracking-widest">Рядом с вами</p>
        </div>
        <div className="w-10" />
      </header>

      <main className="pt-20 px-4 space-y-10">
        {hasCards ? (
          <>
            {visibleCards.map((card, idx) => (
              <CardComponent
                key={card.venue_id}
                card={card}
                rank={idx}
                onOpenVenue={onOpenVenue}
                onOpenFeedback={onOpenFeedback}
              />
            ))}
            {hasMore && !showAll && (
              <button
                onClick={() => { setShowAll(true); trackEvent('show_more_clicked') }}
                className="w-full py-4 rounded-xl border border-[#cefc20]/30 bg-[#cefc20]/5 text-[#cefc20] font-['Manrope'] font-bold text-base active:scale-[0.98] transition-all flex items-center justify-center gap-2"
              >
                <span className="material-symbols-outlined text-xl">expand_more</span>
                Покажи ещё {cards.length - primaryCount} вариант{cards.length - primaryCount === 1 ? '' : cards.length - primaryCount < 5 ? 'а' : 'ов'}
              </button>
            )}
          </>
        ) : (
          <>
            <div className="bg-[#201f1f] rounded-xl p-5 text-sm text-[#ababab] leading-relaxed whitespace-pre-wrap">
              {responseText}
            </div>
            {venues && venues.length > 0 && (
              <div className="space-y-3">
                {venues.map((v, i) => (
                  <article key={i} className="bg-[#201f1f] rounded-xl p-5">
                    <div className="flex justify-between items-start">
                      <div>
                        <h3 className="font-['Manrope'] text-lg font-bold text-white">{v.name}</h3>
                        {v.cuisine && <p className="text-[#ababab] text-sm mt-0.5">{v.cuisine}</p>}
                      </div>
                      {v.id && (
                        <button
                          onClick={() => onOpenVenue?.(v.id!)}
                          className="text-[#cefc20] p-1"
                        >
                          <span className="material-symbols-outlined">chevron_right</span>
                        </button>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            )}
          </>
        )}

        {/* Soft-conversion banner for guest users */}
        {showBanner && (
          <div className="bg-[#262626] rounded-xl p-5 flex flex-col items-center text-center space-y-3">
            <span className="material-symbols-outlined text-[#cefc20] text-3xl">bookmark_add</span>
            <h3 className="font-['Manrope'] text-lg font-bold text-white">Сохранить предпочтения?</h3>
            <p className="text-[#ababab] text-sm leading-relaxed">
              Рекомендации станут точнее — сервис запомнит ваши ограничения
            </p>
            <button
              onClick={() => {
                trackEvent('soft_conversion_accepted')
                onStartOnboarding?.()
              }}
              className="w-full h-11 bg-[#cefc20] text-[#0e0e0e] font-['Inter'] font-bold text-sm rounded-lg flex items-center justify-center gap-2 active:scale-95 transition-transform"
            >
              Настроить профиль
              <span className="material-symbols-outlined text-lg">arrow_forward</span>
            </button>
            <button
              onClick={() => {
                trackEvent('soft_conversion_dismissed')
                setBannerDismissed(true)
              }}
              className="text-[#ababab] text-sm hover:text-white transition-colors"
            >
              Позже
            </button>
          </div>
        )}

        {venuesCount < 1 && !hasCards && (
          <p className="text-sm text-[#ababab] text-center py-4">
            Для большего выбора попробуй другой запрос
          </p>
        )}
      </main>
    </div>
  )
}
