import { useEffect, useState } from 'react'
import { getEvents, getEventsToday, getEventsWeek, getEventsByInterest, getInterests, getCityEvents, type VenueEvent, type InterestMeta } from '../api/client'

const TYPE_TABS = [
  { key: 'all', label: 'Все', icon: 'calendar_month', categories: undefined },
  { key: 'event', label: 'Мероприятия', icon: 'celebration', categories: undefined },
  { key: 'dance', label: 'Потанцевать', icon: 'nightlife', categories: 'karaoke,dj,party,live_music' },
  { key: 'promo', label: 'Акции', icon: 'local_offer', categories: undefined },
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

const RU_MONTHS_SHORT = ['янв', 'фев', 'мар', 'апр', 'май', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']

function formatDate(dateStr: string | null): string | null {
  if (!dateStr) return null
  const parts = dateStr.split('-')
  if (parts.length < 3) return null
  const month = parseInt(parts[1], 10)
  const day = parseInt(parts[2], 10)
  if (isNaN(month) || isNaN(day)) return null
  return `${day} ${RU_MONTHS_SHORT[month - 1]}`
}

function getUpcomingDate(dow: number): string {
  const today = new Date()
  const todayDow = (today.getDay() + 6) % 7
  let diff = dow - todayDow
  if (diff < 0) diff += 7
  const d = new Date(today)
  d.setDate(today.getDate() + diff)
  return `${d.getDate()} ${RU_MONTHS_SHORT[d.getMonth()]}`
}

function sortEvents(list: VenueEvent[]): VenueEvent[] {
  return [...list].sort((a, b) => {
    const aRec = a.is_recurring === 1
    const bRec = b.is_recurring === 1
    // Non-recurring upcoming events first
    if (!aRec && !bRec) {
      const ad = a.event_date || '9999-99-99'
      const bd = b.event_date || '9999-99-99'
      return ad < bd ? -1 : ad > bd ? 1 : 0
    }
    // Recurring after fixed, but recurring before very far future (> 60 days)
    const FAR = new Date()
    FAR.setDate(FAR.getDate() + 60)
    const farStr = FAR.toISOString().slice(0, 10)
    if (!aRec && !bRec) return 0
    if (aRec && !bRec) {
      return (b.event_date || '9999') > farStr ? -1 : 1
    }
    if (!aRec && bRec) {
      return (a.event_date || '9999') > farStr ? 1 : -1
    }
    return (a.day_of_week ?? 9) - (b.day_of_week ?? 9)
  })
}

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
      const tab = TYPE_TABS.find(t => t.key === activeType)
      const promise = activeInterest
        ? getEventsByInterest(activeInterest)
        : tab?.categories
          ? getEvents(undefined, 50, tab.categories)
          : getEvents(activeType === 'all' || activeType === 'dance' ? undefined : activeType, 50)
      promise.then(data => { setEvents(sortEvents(data)); setLoading(false) }).catch(() => setLoading(false))
    } else if (view === 'today') {
      getEventsToday().then(data => { setTodayData(data); setLoading(false) }).catch(() => setLoading(false))
    } else if (view === 'week') {
      getEventsWeek().then(data => { setWeekData(data); setLoading(false) }).catch(() => setLoading(false))
    } else if (view === 'city') {
      getCityEvents(100).then(data => { setCityData(sortEvents(data)); setLoading(false) }).catch(() => setLoading(false))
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

      {/* Filters — feed only */}
      {view === 'feed' && (
        <div className="flex gap-2 overflow-x-auto no-scrollbar mb-4 -mx-1 px-1">
          {TYPE_TABS.map(t => (
            <button
              key={t.key}
              onClick={() => { setActiveType(t.key); setActiveInterest(null) }}
              className={`flex items-center gap-1.5 whitespace-nowrap px-4 py-2 rounded-full font-['Inter'] text-xs uppercase tracking-wider font-bold transition-all shrink-0 ${
                activeType === t.key && !activeInterest
                  ? 'bg-gradient-to-b from-[#9B2335] to-[#6B1015] text-white shadow-[0_0_15px_rgba(192,57,43,0.3)]'
                  : 'bg-[#251e1b] text-[#ababab]'
              }`}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 14 }}>{t.icon}</span>
              {t.label}
            </button>
          ))}
          {interests.map(int => (
            <button
              key={int.key}
              onClick={() => setActiveInterest(activeInterest === int.key ? null : int.key)}
              className={`flex items-center gap-1.5 whitespace-nowrap px-4 py-2 rounded-full text-xs font-bold uppercase tracking-wider transition-all shrink-0 ${
                activeInterest === int.key
                  ? 'bg-gradient-to-b from-[#9B2335] to-[#6B1015] text-white shadow-[0_0_15px_rgba(192,57,43,0.3)]'
                  : 'bg-[#251e1b] text-[#ababab]'
              }`}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 14 }}>{int.icon}</span>
              {int.label}
            </button>
          ))}
        </div>
      )}

      {loading ? (
        <div className="flex justify-center py-12">
          <div className="animate-spin w-8 h-8 border-2 border-[#C0392B] border-t-transparent rounded-full" />
        </div>
      ) : view === 'feed' ? (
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
            const dateStr = getUpcomingDate(dow)
            return (
              <div key={dow}>
                <div className="flex items-center gap-2 mb-2">
                  <span className="text-[#C0392B] font-bold text-sm">{DOW_SHORT[dow]}</span>
                  <span className="text-[#ababab] text-xs">{dateStr}</span>
                  <span className="text-[#3a2e2b] text-xs">·</span>
                  <span className="text-[#ababab] text-xs">{dayEvents.length} {dayEvents.length === 1 ? 'событие' : 'событий'}</span>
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
  const isRecurring = ev.is_recurring === 1
  const typeLabel = isRecurring
    ? 'Постоянно'
    : { event: 'Мероприятие', promo: 'Акция', discount: 'Скидка', lunch: 'Ланч', regular: 'Постоянно' }[ev.type] || ''
  const dateLabel = isRecurring ? null : formatDate(ev.event_date)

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
          <div className="absolute bottom-2 left-3 right-3 flex items-center justify-between">
            <span
              className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full"
              style={{ background: catColor + '22', color: catColor }}
            >
              {typeLabel}
            </span>
            {dateLabel && (
              <span className="text-[11px] font-bold text-white bg-black/50 px-2 py-0.5 rounded-full">
                {dateLabel}
              </span>
            )}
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
            <button
              className="w-full text-left"
              onClick={onToggle}
            >
              <h3 className="text-white text-sm font-semibold leading-tight pr-4">
                {ev.title}
              </h3>
            </button>
            {/* Venue + meta */}
            <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 mt-1.5">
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
              {/* Date for non-recurring (without image or in compact) */}
              {dateLabel && (compact || !ev.image_url) && (
                <span className="text-[#e6c097] text-xs font-semibold flex items-center gap-0.5">
                  <span className="material-symbols-outlined" style={{ fontSize: 12 }}>calendar_today</span>
                  {dateLabel}
                </span>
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
                  {ev.price} {/^\d+$/.test(ev.price) ? '₽' : ''}
                </span>
              )}
              {isRecurring && ev.day_of_week_name && (
                <span className="text-[#ababab] text-xs flex items-center gap-0.5">
                  <span className="material-symbols-outlined" style={{ fontSize: 12 }}>event_repeat</span>
                  {ev.day_of_week_name}
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-1 shrink-0">
            {compact && ev.image_url && (
              <img
                src={ev.image_url}
                alt=""
                className="w-10 h-10 rounded-lg object-cover"
                loading="lazy"
                onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }}
              />
            )}
            {ev.description && (
              <span
                className="material-symbols-outlined text-[#ababab] transition-transform duration-200"
                style={{ fontSize: 16, transform: expanded ? 'rotate(180deg)' : 'rotate(0deg)' }}
                onClick={onToggle}
              >
                expand_more
              </span>
            )}
          </div>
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
