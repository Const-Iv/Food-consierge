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
}

interface ResultsProps {
  responseText: string
  venuesCount: number
  cards?: VenueCard[]
  venues?: Array<{ id?: number; name: string; address?: string; cuisine?: string }>
  onBack: () => void
  onOpenVenue?: (venueId: number, fitExplanation?: string) => void
  onOpenFeedback?: (venueName: string) => void
}

function relationshipColor(type: string | null): string {
  switch (type) {
    case 'familiar': return 'bg-green-100 text-green-800'
    case 'tried_once':
    case 'worth_trying': return 'bg-blue-100 text-blue-800'
    case 'new':
    default: return 'bg-gray-100 text-gray-600'
  }
}

function StarRating({ rating, source }: { rating: number | null; source: string }) {
  if (!rating) return null
  const full = Math.floor(rating)
  const half = rating - full >= 0.25
  return (
    <span className="inline-flex items-center gap-0.5 text-xs text-gray-500">
      <span className="text-amber-500">
        {'★'.repeat(full)}{half ? '½' : ''}
      </span>
      <span>{rating.toFixed(1)}</span>
      <span className="text-gray-400">{source}</span>
    </span>
  )
}

function CardComponent({
  card,
  onOpenVenue,
  onOpenFeedback,
}: {
  card: VenueCard
  onOpenVenue?: (venueId: number, fitExplanation?: string) => void
  onOpenFeedback?: (venueName: string) => void
}) {
  return (
    <div className="bg-white rounded-xl shadow-md overflow-hidden">
      {/* Photo */}
      {card.photo && (
        <div className="h-36 w-full overflow-hidden">
          <img
            src={card.photo}
            alt={card.name}
            className="w-full h-full object-cover"
            onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }}
          />
        </div>
      )}

      <div className="p-4 space-y-3">
        {/* Header: name + relationship badge */}
        <div className="flex items-start justify-between gap-2">
          <h3 className="font-bold text-base leading-tight">{card.name}</h3>
          {card.relationship_label && (
            <span className={`shrink-0 text-xs font-medium px-2 py-0.5 rounded-full ${relationshipColor(card.relationship_type)}`}>
              {card.relationship_label}
            </span>
          )}
        </div>

        {/* Address */}
        {card.address && (
          <p className="text-xs text-gray-400 -mt-1">{card.address}</p>
        )}

        {/* Meta line */}
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-gray-600">
          {card.distance_km != null && (
            <span>{card.distance_km < 1 ? `${Math.round(card.distance_km * 1000)} м` : `${card.distance_km.toFixed(1)} км`}</span>
          )}
          {card.eta_minutes != null && (
            <span>~{card.eta_minutes} мин</span>
          )}
          {card.avg_check != null && (
            <span>~{card.avg_check} ₽</span>
          )}
          <StarRating rating={card.rating_2gis} source="2GIS" />
          <StarRating rating={card.rating_yandex} source="Я" />
        </div>

        {/* Fit bullets */}
        {card.fit_bullets && card.fit_bullets.length > 0 && (
          <ul className="space-y-1">
            {card.fit_bullets.map((bullet, i) => (
              <li key={i} className="flex items-start gap-1.5 text-sm text-gray-700">
                <span className="text-green-500 mt-0.5 shrink-0">✓</span>
                <span>{bullet}</span>
              </li>
            ))}
          </ul>
        )}

        {/* Menu options */}
        {card.menu_options && card.menu_options.length > 0 && (
          <div className="grid grid-cols-2 gap-2">
            {card.menu_options.map((opt, i) => (
              <div key={i} className="bg-[#fefccf]/40 border border-[#795900]/10 rounded-lg p-2.5">
                <p className="font-semibold text-xs text-[#795900] mb-1.5">{opt.role_label}</p>
                <ul className="space-y-0.5">
                  {opt.items.map((item, j) => (
                    <li key={j} className="flex justify-between text-xs text-gray-600">
                      <span className="truncate mr-1">{item.name}</span>
                      <span className="shrink-0 font-medium">{item.price}₽</span>
                    </li>
                  ))}
                </ul>
                <div className="mt-1.5 pt-1 border-t border-[#795900]/10 text-xs font-bold text-[#795900] text-right">
                  {opt.total_price} ₽
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Risk note */}
        {card.risk_note && (
          <div className="bg-yellow-50 border border-yellow-200 rounded-lg px-3 py-2 text-xs text-yellow-800 flex items-start gap-1.5">
            <span className="shrink-0 mt-0.5">⚠</span>
            <span>{card.risk_note}</span>
          </div>
        )}

        {/* Actions */}
        <div className="flex items-center gap-2 pt-1">
          {card.phone && (
            <a
              href={`tel:${card.phone}`}
              className="flex items-center justify-center w-9 h-9 rounded-full bg-green-50 text-green-600 text-lg"
              title="Позвонить"
            >
              📞
            </a>
          )}
          {card.url_2gis && (
            <a
              href={card.url_2gis}
              target="_blank"
              rel="noopener noreferrer"
              className="text-xs text-blue-600 underline"
            >
              2GIS
            </a>
          )}
          {card.url_yandex && (
            <a
              href={card.url_yandex}
              target="_blank"
              rel="noopener noreferrer"
              className="text-xs text-blue-600 underline"
            >
              Яндекс
            </a>
          )}
          {card.maps_url && (
            <a
              href={card.maps_url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-xs text-blue-600 underline"
            >
              Карта
            </a>
          )}
          <div className="flex-1" />
          {onOpenVenue && (
            <button
              onClick={() => onOpenVenue(card.venue_id, card.fit_explanation ?? undefined)}
              className="text-xs font-medium text-[#9f402d] px-3 py-1.5 rounded-lg border border-[#9f402d]/30 hover:bg-[#9f402d]/5 transition-colors"
            >
              Подробнее →
            </button>
          )}
        </div>

        {/* Feedback */}
        {onOpenFeedback && (
          <button
            onClick={() => onOpenFeedback(card.name)}
            className="w-full text-center text-xs text-[var(--amber)] py-1.5 border-t border-gray-100 mt-1"
          >
            Как прошло? Оставить отзыв
          </button>
        )}
      </div>
    </div>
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
    <div className="p-4 pb-20">
      <button onClick={onBack} className="text-[#9f402d] mb-4">&larr; Назад</button>
      <h2 className="text-lg font-bold mb-3">
        {venuesCount >= 3 ? 'Подходящие варианты' : `Нашёл ${venuesCount} вариантов`}
      </h2>

      {/* Structured venue cards */}
      {hasCards ? (
        <div className="space-y-4">
          {cards.map((card) => (
            <CardComponent
              key={card.venue_id}
              card={card}
              onOpenVenue={onOpenVenue}
              onOpenFeedback={onOpenFeedback}
            />
          ))}
        </div>
      ) : (
        <>
          {/* Fallback: plain text response */}
          <div className="bg-white rounded-lg shadow p-4 whitespace-pre-wrap text-sm leading-relaxed">
            {responseText}
          </div>

          {/* Legacy venue list */}
          {venues && venues.length > 0 && (
            <div className="mt-4 space-y-2">
              {venues.map((v, i) => (
                <div key={i} className="bg-white rounded-lg shadow-sm p-3">
                  <button
                    onClick={() => v.id && onOpenVenue?.(v.id)}
                    disabled={!v.id}
                    className="w-full text-left flex justify-between items-center disabled:opacity-60"
                  >
                    <div>
                      <p className="font-medium text-sm">{v.name}</p>
                      {v.cuisine && <p className="text-xs text-gray-500">{v.cuisine}</p>}
                      {v.address && <p className="text-xs text-gray-400">{v.address}</p>}
                    </div>
                    {v.id && <span className="text-gray-400 text-sm">&rarr;</span>}
                  </button>
                  {onOpenFeedback && (
                    <button
                      onClick={() => onOpenFeedback(v.name)}
                      className="mt-2 text-xs text-[var(--amber)] underline"
                    >
                      Как прошло?
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {venuesCount < 3 && (
        <p className="text-sm text-gray-500 mt-4">Для большего выбора попробуй другой запрос</p>
      )}
    </div>
  )
}
