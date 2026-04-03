import { useEffect, useState } from 'react'
import { getEvents, getEventsWeek, type VenueEvent } from '../api/client'

const TYPE_TABS = [
  { key: 'all', label: 'Все', icon: 'calendar_month' },
  { key: 'event', label: 'События', icon: 'celebration' },
  { key: 'regular', label: 'Постоянные', icon: 'event_repeat' },
  { key: 'promo', label: 'Акции', icon: 'local_offer' },
  { key: 'lunch', label: 'Ланчи', icon: 'restaurant' },
] as const

const CAT_ICONS: Record<string, string> = {
  live_music: 'music_note',
  dj: 'headphones',
  quiz: 'quiz',
  standup: 'mic',
  karaoke: 'karaoke',
  masterclass: 'school',
  tasting: 'wine_bar',
  brunch: 'brunch_dining',
  kids: 'child_care',
  sports: 'sports_soccer',
  party: 'nightlife',
  promo: 'local_offer',
  discount: 'percent',
  lunch: 'restaurant',
}

const CAT_COLORS: Record<string, string> = {
  live_music: '#e6c097',
  dj: '#a78bfa',
  quiz: '#fbbf24',
  standup: '#f87171',
  karaoke: '#fb923c',
  masterclass: '#34d399',
  tasting: '#c084fc',
  brunch: '#fdba74',
  kids: '#f9a8d4',
  sports: '#60a5fa',
  party: '#e879f9',
  promo: '#fbbf24',
  discount: '#34d399',
  lunch: '#38bdf8',
}

const DOW_SHORT = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']

interface Props {
  onOpenVenue?: (venueId: number) => void
}

export default function Events({ onOpenVenue }: Props) {
  const [events, setEvents] = useState<VenueEvent[]>([])
  const [weekData, setWeekData] = useState<Record<string, VenueEvent[]>>({})
  const [loading, setLoading] = useState(true)
  const [activeType, setActiveType] = useState<string>('event')
  const [view, setView] = useState<'feed' | 'week'>('feed')
  const [expandedId, setExpandedId] = useState<number | null>(null)

  useEffect(() => {
    setLoading(true)
    const typeParam = activeType === 'all' ? undefined : activeType
    getEvents(typeParam, 50).then(data => {
      setEvents(data)
      setLoading(false)
    }).catch(() => setLoading(false))
  }, [activeType])

  useEffect(() => {
    if (view === 'week') {
      getEventsWeek().then(setWeekData).catch(() => {})
    }
  }, [view])

  // Type counts available for future use
  // const typeCounts = events.reduce<Record<string, number>>((acc, e) => { acc[e.type] = (acc[e.type] || 0) + 1; return acc }, {})

  return (
    <div className="min-h-screen bg-[#181210] px-4 pt-6 pb-4">
      {/* Header */}
      <div className="flex items-center justify-between mb-5">
        <h1 className="font-['Noto_Serif'] text-2xl text-[#e6c097]">Афиша</h1>
        <div className="flex gap-1 bg-[#2a2420] rounded-lg p-0.5">
          <button
            onClick={() => setView('feed')}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-all ${
              view === 'feed' ? 'bg-[#3a3230] text-[#e6c097]' : 'text-[#9b8f83]'
            }`}
          >
            Лента
          </button>
          <button
            onClick={() => setView('week')}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-all ${
              view === 'week' ? 'bg-[#3a3230] text-[#e6c097]' : 'text-[#9b8f83]'
            }`}
          >
            Неделя
          </button>
        </div>
      </div>

      {/* Type pills */}
      <div className="flex gap-2 overflow-x-auto no-scrollbar mb-5 -mx-1 px-1">
        {TYPE_TABS.map(t => (
          <button
            key={t.key}
            onClick={() => setActiveType(t.key)}
            className={`flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs font-semibold whitespace-nowrap transition-all shrink-0 ${
              activeType === t.key
                ? 'bg-[#e6c097] text-[#181210]'
                : 'bg-[#2a2420] text-[#9b8f83] hover:text-[#d2c4b8]'
            }`}
          >
            <span className="material-symbols-outlined" style={{ fontSize: 16 }}>{t.icon}</span>
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="flex justify-center py-12">
          <div className="animate-spin w-8 h-8 border-2 border-[#e6c097] border-t-transparent rounded-full" />
        </div>
      ) : view === 'feed' ? (
        /* Feed view */
        <div className="space-y-3">
          {events.length === 0 && (
            <p className="text-center text-[#9b8f83] py-8">Нет событий</p>
          )}
          {events.map(ev => (
            <EventCard
              key={ev.id}
              event={ev}
              expanded={expandedId === ev.id}
              onToggle={() => setExpandedId(expandedId === ev.id ? null : ev.id)}
              onOpenVenue={onOpenVenue}
            />
          ))}
        </div>
      ) : (
        /* Week view */
        <div className="space-y-4">
          {[0, 1, 2, 3, 4, 5, 6].map(dow => {
            const dayEvents = weekData[String(dow)] || []
            if (dayEvents.length === 0) return null
            return (
              <div key={dow}>
                <div className="flex items-center gap-2 mb-2">
                  <span className="text-[#e6c097] font-semibold text-sm">{DOW_SHORT[dow]}</span>
                  <span className="text-[#9b8f83] text-xs">{dayEvents.length} событий</span>
                  <div className="flex-1 h-px bg-[#2a2420]" />
                </div>
                <div className="space-y-2">
                  {dayEvents.map(ev => (
                    <EventCard
                      key={ev.id}
                      event={ev}
                      compact
                      expanded={expandedId === ev.id}
                      onToggle={() => setExpandedId(expandedId === ev.id ? null : ev.id)}
                      onOpenVenue={onOpenVenue}
                    />
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}


function EventCard({
  event: ev,
  compact,
  expanded,
  onToggle,
  onOpenVenue,
}: {
  event: VenueEvent
  compact?: boolean
  expanded?: boolean
  onToggle?: () => void
  onOpenVenue?: (venueId: number) => void
}) {
  const catIcon = CAT_ICONS[ev.category] || CAT_ICONS[ev.type] || 'event'
  const catColor = CAT_COLORS[ev.category] || CAT_COLORS[ev.type] || '#9b8f83'
  const typeLabel = { event: 'Мероприятие', promo: 'Акция', discount: 'Скидка', lunch: 'Ланч', regular: 'Постоянно' }[ev.type] || ''

  return (
    <div
      className="glass-panel rounded-xl overflow-hidden transition-all"
      style={{ borderLeft: `3px solid ${catColor}` }}
    >
      {/* Image */}
      {ev.image_url && !compact && (
        <div className="relative h-40 overflow-hidden">
          <img
            src={ev.image_url}
            alt=""
            className="w-full h-full object-cover"
            loading="lazy"
            onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }}
          />
          <div className="absolute inset-0 bg-gradient-to-t from-[#181210] via-transparent to-transparent" />
          <div className="absolute bottom-2 left-3 flex gap-1.5">
            <span
              className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full"
              style={{ background: catColor + '22', color: catColor }}
            >
              {typeLabel}
            </span>
          </div>
        </div>
      )}

      <div className="p-3">
        {/* Header row */}
        <div className="flex items-start gap-2">
          <span
            className="material-symbols-outlined shrink-0 mt-0.5"
            style={{ fontSize: 18, color: catColor }}
          >
            {catIcon}
          </span>
          <div className="flex-1 min-w-0">
            <h3
              className="text-[#e8ddd3] text-sm font-semibold leading-tight cursor-pointer"
              onClick={onToggle}
            >
              {ev.title}
            </h3>
            {/* Venue + meta */}
            <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 mt-1">
              {ev.venue_name && (
                <button
                  onClick={() => ev.venue_id && onOpenVenue?.(ev.venue_id)}
                  className="text-[#e6c097] text-xs font-medium hover:underline"
                >
                  {ev.venue_name}
                </button>
              )}
              {ev.event_time && (
                <span className="text-[#9b8f83] text-xs flex items-center gap-0.5">
                  <span className="material-symbols-outlined" style={{ fontSize: 12 }}>schedule</span>
                  {ev.event_time}
                </span>
              )}
              {ev.price && (
                <span className="text-[#9b8f83] text-xs flex items-center gap-0.5">
                  <span className="material-symbols-outlined" style={{ fontSize: 12 }}>payments</span>
                  {ev.price} {/^\d+$/.test(ev.price) ? '\u20bd' : ''}
                </span>
              )}
              {ev.is_recurring === 1 && ev.day_of_week_name && (
                <span className="text-[#9b8f83] text-xs flex items-center gap-0.5">
                  <span className="material-symbols-outlined" style={{ fontSize: 12 }}>event_repeat</span>
                  {ev.day_of_week_name}
                </span>
              )}
            </div>
          </div>

          {compact && ev.image_url && (
            <img
              src={ev.image_url}
              alt=""
              className="w-10 h-10 rounded-lg object-cover shrink-0"
              loading="lazy"
              onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }}
            />
          )}
        </div>

        {/* Expanded description */}
        {expanded && ev.description && (
          <div className="mt-2 pt-2 border-t border-[#2a2420]">
            <p className="text-[#a89d93] text-xs leading-relaxed whitespace-pre-line">
              {ev.description}
            </p>
            {ev.source_url && (
              <a
                href={ev.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 mt-2 text-[#e6c097] text-xs opacity-70 hover:opacity-100"
              >
                <span className="material-symbols-outlined" style={{ fontSize: 12 }}>open_in_new</span>
                Источник
              </a>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
