import { useRef, useEffect, useState } from 'react'
import { trackEvent } from '../api/client'

interface MenuItem {
  name: string
  price: number | null
}

interface MenuOption {
  role: string
  role_label: string
  items: MenuItem[]
  total_price: number | null
}

interface MatchedDish {
  name: string
  price: number | null
  category: string | null
  match_reasons: string[]
  match_strength: number
}

export interface VenueCard {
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
  total_score: number | null
  fit_explanation: string | null
  fit_bullets: string[]
  search_stage: string | null
  matched_dishes: MatchedDish[]
  menu_options: MenuOption[]
  risk_note: string | null
  confidence_level: string | null
  phone: string | null
  url_2gis: string | null
  url_yandex: string | null
  maps_url: string | null
  photo: string | null
}

interface ResultsProps {
  responseText: string
  venuesCount: number
  cards?: VenueCard[]
  venues?: Array<{ id?: number; name: string; address?: string; cuisine?: string }>
  onBack: () => void
  onOpenVenue?: (venueId: number, card?: VenueCard) => void
  onOpenFeedback?: (venueName: string) => void
}

function confidenceBadge(level: string | null): { label: string; cls: string } {
  switch (level) {
    case 'high': return { label: 'Отличный выбор', cls: 'bg-[#832b1b]/80 text-[#ffb4a5] border-[#ffb4a5]/20' }
    case 'medium': return { label: 'Хороший вариант', cls: 'bg-[#3b3331]/80 text-[#cac99f] border-[#cac99f]/20' }
    default: return { label: 'Новинка', cls: 'bg-[#251e1c]/80 text-[#d2c4b8] border-[#d2c4b8]/20' }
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

  const matchedDishes = card.matched_dishes?.slice(0, menuExpanded ? 3 : 2) ?? []
  const hasMoreMatches = (card.matched_dishes?.length ?? 0) > 2
  const firstOption = card.menu_options?.[0]
  const optionItems = firstOption?.items?.slice(0, 3) ?? []

  return (
    <article ref={cardRef} className="relative group">
      {/* Photo hero or placeholder */}
      <div className={`w-full overflow-hidden rounded-xl relative ${hasPhoto ? 'aspect-[4/5]' : 'bg-[#251e1c] h-48'}`}>
        {hasPhoto ? (
          <>
            <img
              src={card.photo!}
              alt={card.name}
              className="w-full h-full object-cover transition-transform duration-700 group-active:scale-105"
              onError={(e) => {
                const el = e.target as HTMLImageElement
                el.parentElement!.classList.remove('aspect-[4/5]')
                el.parentElement!.classList.add('h-48', 'bg-[#251e1c]')
                el.style.display = 'none'
              }}
            />
            {/* Gradient overlay */}
            <div className="absolute inset-0 bg-gradient-to-t from-[#181210] via-[#181210]/40 to-transparent" />
          </>
        ) : (
          <div className="w-full h-full flex items-center justify-center">
            <span className="material-symbols-outlined text-[#4f453c] text-5xl">restaurant</span>
          </div>
        )}

        {/* Confidence badge */}
        <div className={`absolute top-4 left-4 backdrop-blur-md px-3 py-1 rounded border text-[10px] font-bold uppercase tracking-wider ${badge.cls}`}>
          {badge.label}
        </div>

        {/* Feedback button */}
        {onOpenFeedback && (
          <button
            onClick={() => onOpenFeedback(card.name)}
            className="absolute top-4 right-4 w-8 h-8 rounded bg-[#181210]/60 backdrop-blur-sm flex items-center justify-center text-[#9b8f83] hover:text-[#ffb4a5] transition-colors"
          >
            <span className="material-symbols-outlined text-base">favorite_border</span>
          </button>
        )}

        {/* Name + distance overlay (when photo exists) */}
        {hasPhoto && (
          <div className="absolute bottom-5 left-4 right-4">
            <div className="flex items-end justify-between mb-2">
              <h3 className="font-['Noto_Serif'] text-3xl font-bold text-[#FEFCCF] leading-tight">{card.name}</h3>
              {distanceLabel && (
                <div className="flex items-center gap-1 text-[#e6c097] shrink-0 ml-2">
                  <span className="material-symbols-outlined text-sm">schedule</span>
                  <span className="font-['Inter'] text-sm font-bold">{distanceLabel}</span>
                </div>
              )}
            </div>
            {card.fit_explanation && (
              <p className="text-[#d2c4b8] text-sm leading-relaxed italic border-l-2 border-[#e6c097] pl-3 line-clamp-2">
                "{card.fit_explanation}"
              </p>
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
              <h3 className="font-['Noto_Serif'] text-2xl font-bold text-[#ede0dc]">{card.name}</h3>
              {distanceLabel && (
                <span className="text-[#e6c097] text-sm font-bold shrink-0 ml-2">{distanceLabel}</span>
              )}
            </div>
            <p className="text-[#9b8f83] text-sm mt-0.5">
              {[card.cuisine, card.avg_check && `~${card.avg_check}₽`].filter(Boolean).join(' · ')}
            </p>
            {card.fit_explanation && (
              <p className="text-[#d2c4b8] text-sm mt-2 italic border-l-2 border-[#e6c097] pl-3">
                "{card.fit_explanation}"
              </p>
            )}
          </div>
        )}

        {/* Exact matches */}
        {matchedDishes.length > 0 && (
          <div>
            <div className="mb-2 flex items-center justify-between">
              <p className="font-['Inter'] text-[10px] text-[#e6c097] uppercase tracking-[0.24em]">Найдено по запросу</p>
              {card.search_stage && card.search_stage !== 'nearby' && (
                <span className="text-[10px] uppercase tracking-wider text-[#9b8f83]">
                  {card.search_stage === 'extended' ? 'Расширенный поиск' : 'Вся база'}
                </span>
              )}
            </div>
            <div className="grid grid-cols-1 gap-2">
              {matchedDishes.map((dish, j) => (
                <div key={j} className="bg-[#251e1c] p-3 rounded-lg border-l-2 border-[#e6c097]">
                  <div className="flex items-start justify-between gap-3">
                    <p className="font-['Inter'] text-sm font-semibold text-[#ede0dc] leading-snug">{dish.name}</p>
                    {dish.price != null && (
                      <p className="text-lg font-bold text-[#ede0dc] shrink-0">{dish.price} ₽</p>
                    )}
                  </div>
                  {dish.match_reasons.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {dish.match_reasons.slice(0, 2).map((reason) => (
                        <span key={reason} className="text-[10px] uppercase tracking-wider bg-[#3b3331] text-[#d2c4b8] px-2 py-1 rounded">
                          {reason}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
            {hasMoreMatches && (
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
                className="mt-2 w-full text-[#9b8f83] text-xs flex items-center justify-center gap-1 hover:text-[#e6c097] transition-colors"
              >
                <span className="material-symbols-outlined text-sm">
                  {menuExpanded ? 'expand_less' : 'expand_more'}
                </span>
                {menuExpanded ? 'Свернуть' : 'Показать ещё'}
              </button>
            )}
          </div>
        )}

        {/* Secondary combo */}
        {optionItems.length > 0 && (
          <div className="bg-[#201a18] rounded-lg p-3">
            <p className="font-['Inter'] text-[10px] text-[#9b8f83] uppercase tracking-[0.24em] mb-2">
              {firstOption?.role_label || 'Ещё вариант'}
            </p>
            <div className="space-y-2">
              {optionItems.map((item, j) => (
                <div key={j} className="flex items-center justify-between gap-3">
                  <p className="text-sm text-[#d2c4b8]">{item.name}</p>
                  {item.price != null && <p className="text-sm font-semibold text-[#ede0dc] shrink-0">{item.price} ₽</p>}
                </div>
              ))}
            </div>
            {firstOption?.total_price != null && (
              <div className="mt-3 pt-3 border-t border-[#4f453c]/30 flex items-center justify-between">
                <p className="text-xs uppercase tracking-wider text-[#9b8f83]">Итого</p>
                <p className="text-sm font-bold text-[#e6c097]">{firstOption.total_price} ₽</p>
              </div>
            )}
          </div>
        )}

        {/* Risk note */}
        {card.risk_note && (
          <div className="bg-[#201a18] px-3 py-2.5 rounded-lg flex items-center gap-2">
            <span className="material-symbols-outlined text-[#ffb4a5] text-base shrink-0">report_problem</span>
            <span className="text-[#d2c4b8] text-xs font-medium uppercase tracking-wider">{card.risk_note}</span>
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
              className="flex-1 h-11 bg-[#3b3331] flex items-center justify-center border border-[#4f453c] hover:bg-[#e6c097] hover:text-[#432b0e] hover:border-[#e6c097] transition-colors rounded-lg"
            >
              <span className="font-['Inter'] text-[11px] font-bold uppercase tracking-widest text-[#ede0dc]">2GIS</span>
            </a>
          )}
          {card.url_yandex && (
            <a
              href={card.url_yandex}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => trackEvent('primary_cta_clicked', { venue_id: card.venue_id, venue_name: card.name, cta: 'yandex', rank })}
              className="flex-1 h-11 bg-[#3b3331] flex items-center justify-center border border-[#4f453c] hover:bg-[#e6c097] hover:text-[#432b0e] hover:border-[#e6c097] transition-colors rounded-lg"
            >
              <span className="font-['Inter'] text-[11px] font-bold uppercase tracking-widest text-[#ede0dc]">Яндекс</span>
            </a>
          )}
          {!card.url_2gis && !card.url_yandex && onOpenVenue && (
            <button
              onClick={() => {
                trackEvent('primary_cta_clicked', { venue_id: card.venue_id, venue_name: card.name, cta: 'detail', rank })
                onOpenVenue(card.venue_id, card)
              }}
              className="flex-1 h-11 bg-[#e6c097] text-[#432b0e] font-bold text-sm rounded-lg flex items-center justify-center gap-2 active:scale-95 transition-transform"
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
              className="w-11 h-11 bg-[#832b1b] text-[#ffb4a5] flex items-center justify-center rounded-lg hover:bg-[#ffb4a5] hover:text-[#611205] transition-colors"
            >
              <span className="material-symbols-outlined text-lg">call</span>
            </a>
          )}
          {(card.url_2gis || card.url_yandex) && onOpenVenue && (
            <button
              onClick={() => onOpenVenue(card.venue_id, card)}
              className="w-11 h-11 bg-[#3b3331] border border-[#4f453c] text-[#d2c4b8] flex items-center justify-center rounded-lg hover:bg-[#e6c097] hover:text-[#432b0e] hover:border-[#e6c097] transition-colors"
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
  venues,
  onBack,
  onOpenVenue,
  onOpenFeedback,
}: ResultsProps) {
  const hasCards = cards && cards.length > 0

  return (
    <div className="min-h-screen bg-[#181210]">
      {/* Header */}
      <header className="fixed top-0 w-full z-40 flex items-center justify-between px-5 h-16 glass-nav border-b border-[#4f453c]/30">
        <button
          onClick={onBack}
          className="p-2 text-[#9b8f83] hover:text-[#e6c097] transition-colors"
        >
          <span className="material-symbols-outlined">arrow_back</span>
        </button>
        <div className="text-center">
          <h1 className="font-['Noto_Serif'] font-bold text-lg text-[#e6c097] leading-tight">
            {venuesCount > 0 ? `${venuesCount} вариант${venuesCount === 1 ? '' : venuesCount < 5 ? 'а' : 'ов'}` : 'Результаты'}
          </h1>
          <p className="text-[#9b8f83] text-[11px] uppercase tracking-widest">Рядом с вами</p>
        </div>
        <div className="w-10" />
      </header>

      <main className="pt-20 px-4 space-y-10">
        {hasCards ? (
          cards.map((card, idx) => (
            <CardComponent
              key={card.venue_id}
              card={card}
              rank={idx}
              onOpenVenue={onOpenVenue}
              onOpenFeedback={onOpenFeedback}
            />
          ))
        ) : (
          <>
            <div className="bg-[#251e1c] rounded-xl p-5 text-sm text-[#d2c4b8] leading-relaxed whitespace-pre-wrap">
              {responseText}
            </div>
            {venues && venues.length > 0 && (
              <div className="space-y-3">
                {venues.map((v, i) => (
                  <article key={i} className="bg-[#251e1c] rounded-xl p-5">
                    <div className="flex justify-between items-start">
                      <div>
                        <h3 className="font-['Noto_Serif'] text-lg font-bold text-[#ede0dc]">{v.name}</h3>
                        {v.cuisine && <p className="text-[#9b8f83] text-sm mt-0.5">{v.cuisine}</p>}
                      </div>
                      {v.id && (
                        <button
                          onClick={() => onOpenVenue?.(v.id!)}
                          className="text-[#e6c097] p-1"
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

        {venuesCount < 1 && !hasCards && (
          <p className="text-sm text-[#9b8f83] text-center py-4">
            Для большего выбора попробуй другой запрос
          </p>
        )}
      </main>
    </div>
  )
}
