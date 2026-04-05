import { useEffect, useState } from 'react'
import { getEvents, getEventsToday, getEventsWeek, getEventsByInterest, getInterests, getCityEvents, type VenueEvent, type InterestMeta } from '../api/client'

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
  const [todayData, setTodayData] = useState<VenueEvent[]>([])
  const [cityData, setCityData] = useState<VenueEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [activeType, setActiveType] = useState<string>('event')
  const [activeInterest, setActiveInterest] = useState<string | null>(null)
  const [interests, setInterests] = useState<InterestMeta[]>([])
  const [view, setView] = useState<'feed' | 'today' | 'week' | 'city'>('feed')
  const [expandedId, setExpandedId] = useState<number | null>(null)

  useEffect(() => {
    getInterests().then(setInterests).catch(() => {})
  }, [])

  useEffect(() => {
    setLoading(true)
    if (view === 'feed') {
      const promise = activeInterest
        ? getEventsByInterest(activeInterest)
        : getEvents(activeType === 'all' ? undefined : activeType, 50)
      promise.then(data => { setEvents(data); setLoading(false) }).catch(() => setLoading(false))
    } else if (view === 'today') {
      getEventsToday().then(data => { setTodayData(data); setLoading(false) }).catch(() => setLoading(false))
    } else if (view === 'week') {
      getEventsWeek().then(data => { setWeekData(data); setLoading(false) }).catch(() => setLoading(false))
    } else if (view === 'city') {
      getCityEvents(100).then(data => { setCityData(data); setLoading(false) }).catch(() => setLoading(false))
    }
  }, [view, activeType, activeInterest])

  return (
    <div className="min-h-screen bg-[#180F0B] px-4 pt-6 pb-4">
      {/* Header */}
      <div className="flex items-center justify-between mb-5">
        <h2 className="text-4xl font-['Manrope'] font-extrabold text-white tracking-tight">АФИША</h2>
        <div className="flex p-1 bg-[#131313] rounded-full w-fit">
          {(['feed', 'today', 'week', 'city'] as const).map(v => (
            <button
              key={v}
              onClick={() => setView(v)}
              className={`px-3 py-2 rounded-full font-['Manrope'] text-xs font-bold transition-all ${
                view === v ? 'bg-gradient-to-b from-[#9B2335] to-[#6B1015] text-white' : 'text-[#ababab]'
              }`}
            >
              {v === 'feed' ? 'Лента' : v === 'today' ? 'Сегодня' : v === 'week' ? 'Неделя' : 'Город'}
            </button>
          ))}
        </div>
      </div>

      {/* Type pills — feed only */}
      {view === 'feed' && (
        <>
          <div className="flex gap-2 overflow-x-auto no-scrollbar mb-3 -mx-1 px-1">
            {TYPE_TABS.map(t => (
              <button
                key={t.key}
                onClick={() => { setActiveType(t.key); setActiveInterest(null) }}
                className={`flex items-center gap-1.5 whitespace-nowrap px-5 py-2 rounded-full font-['Inter'] text-xs uppercase tracking-wider font-bold transition-all shrink-0 ${
                  activeType === t.key && !activeInterest
                    ? 'bg-gradient-to-b from-[#9B2335] to-[#6B1015] text-white shadow-[0_0_15px_rgba(192,57,43,0.3)]'
                    : 'bg-[#251e1b] text-[#ababab]'
                }`}
              >
                <span className="material-symbols-outlined" style={{ fontSize: 16 }}>{t.icon}</span>
                {t.label}
              </button>
            ))}
          </div>
          {interests.length > 0 && (
            <div className="flex gap-2 overflow-x-auto no-scrollbar mb-5 -mx-1 px-1">
              {interests.map(int => (
                <button
                  key={int.key}
                  onClick={() => setActiveInterest(activeInterest === int.key ? null : int.key)}
                  className={`flex items-center gap-1.5 whitespace-nowrap px-4 py-1.5 rounded-full text-xs font-medium transition-all shrink-0 border ${
                    activeInterest === int.key
                      ? 'border-[#C0392B]/60 text-[#C0392B] bg-[#C0392B]/10'
                      : 'border-[#262626] text-[#ababab] bg-transparent'
                  }`}
                >
                  <span className="material-symbols-outlined" style={{ fontSize: 14 }}>{int.icon}</span>
                  {int.label}
                </button>
              ))}
            </div>
          )}
        </>
      )}

      {loading ? (
        <div className="flex justify-center py-12">
          <div className="animate-spin w-8 h-8 border-2 border-[#C0392B] border-t-transparent rounded-full" />
        </div>
      ) : view === 'feed' ? (
        /* Feed view */
        <div className="space-y-3">
          {events.length === 0 && (
            <p className="text-center text-[#ababab] py-8">Нет событий</p>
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
      ) : view === 'today' ? (
        /* Today view */
        <div className="space-y-3">
          {todayData.length === 0 ? (
            <p className="text-center text-[#ababab] py-8">Сегодня нет событий</p>
          ) : (
            todayData.map(ev => (
              <EventCard
                key={ev.id}
                event={ev}
                expanded={expandedId === ev.id}
                onToggle={() => setExpandedId(expandedId === ev.id ? null : ev.id)}
                onOpenVenue={onOpenVenue}
              />
            ))
          )}
        </div>
      ) : view === 'city' ? (
        /* City view — all Kirov events */
        <div className="space-y-3">
          {cityData.length === 0 ? (
            <p className="text-center text-[#ababab] py-8">Нет городских событий</p>
          ) : (
            cityData.map(ev => (
              <EventCard
                key={ev.id}
                event={ev}
                expanded={expandedId === ev.id}
                onToggle={() => setExpandedId(expandedId === ev.id ? null : ev.id)}
                onOpenVenue={onOpenVenue}
                cityMode
              />
            ))
          )}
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
                  <span className="text-[#C0392B] font-semibold text-sm">{DOW_SHORT[dow]}</span>
                  <span className="text-[#ababab] text-xs">{dayEvents.length} событий</span>
                  <div className="flex-1 h-px bg-[#251e1b]" />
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
  cityMode,
}: {
  event: VenueEvent
  compact?: boolean
  expanded?: boolean
  onToggle?: () => void
  onOpenVenue?: (venueId: number) => void
  cityMode?: boolean
}) {
  const catIcon = CAT_ICONS[ev.category] || CAT_ICONS[ev.type] || 'event'
  const catColor = CAT_COLORS[ev.category] || CAT_COLORS[ev.type] || '#ababab'
  const typeLabel = { event: 'Мероприятие', promo: 'Акция', discount: 'Скидка', lunch: 'Ланч', regular: 'Постоянно' }[ev.type] || ''

  return (
    <div
      className="bg-[#201f1f] rounded-xl overflow-hidden transition-all"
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
          <div className="absolute inset-0 bg-gradient-to-t from-black via-black/40 to-transparent" />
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
              className="text-white text-sm font-semibold leading-tight cursor-pointer"
              onClick={onToggle}
            >
              {ev.title}
            </h3>
            {/* Venue + meta */}
            <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 mt-1">
              {ev.venue_name && (
                ev.venue_id && !cityMode ? (
                  <button
                    onClick={() => onOpenVenue?.(ev.venue_id!)}
                    className="text-[#C0392B] text-xs font-medium hover:underline"
                  >
                    {ev.venue_name}
                  </button>
                ) : (
                  <span className="text-[#C0392B] text-xs font-medium">{ev.venue_name}</span>
                )
              )}
              {ev.event_time && (
                <span className="text-[#ababab] text-xs flex items-center gap-0.5">
                  <span className="material-symbols-outlined" style={{ fontSize: 12 }}>schedule</span>
                  {ev.event_time}
                </span>
              )}
              {ev.price && (
                <span className="text-[#ababab] text-xs flex items-center gap-0.5">
                  <span className="material-symbols-outlined" style={{ fontSize: 12 }}>payments</span>
                  {ev.price} {/^\d+$/.test(ev.price) ? '\u20bd' : ''}
                </span>
              )}
              {ev.is_recurring === 1 && ev.day_of_week_name && (
                <span className="text-[#ababab] text-xs flex items-center gap-0.5">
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
          <div className="mt-2 pt-2 border-t border-[#262626]">
            <p className="text-[#ababab] text-xs leading-relaxed whitespace-pre-line">
              {ev.description}
            </p>
            {ev.source_url && (
              <a
                href={ev.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 mt-2 text-[#C0392B] text-xs opacity-70 hover:opacity-100"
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
