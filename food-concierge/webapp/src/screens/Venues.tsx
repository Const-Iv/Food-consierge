import { useEffect, useState, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { getVenuesCatalog, type CatalogVenue } from '../api/client'

const CUISINE_LABELS: Record<string, string> = {
  russian: 'Русская',
  european: 'Европейская',
  asian: 'Азиатская',
  italian: 'Итальянская',
  japanese: 'Японская',
  georgian: 'Грузинская',
  uzbek: 'Узбекская',
  korean: 'Корейская',
  chinese: 'Китайская',
  american: 'Американская',
  mexican: 'Мексиканская',
  indian: 'Индийская',
  thai: 'Тайская',
}

const TYPE_LABELS: Record<string, string> = {
  restaurant: 'Ресторан',
  cafe: 'Кафе',
  bar: 'Бар',
  coffee: 'Кофейня',
  fastfood: 'Фастфуд',
  fast_food: 'Фастфуд',
  delivery: 'Доставка',
  darkstore: 'Даркстор',
  bakery: 'Пекарня',
  canteen: 'Столовая',
  shop: 'Магазин',
  pizzeria: 'Пиццерия',
}

const KIROV_CENTER = { lat: 58.6035, lon: 49.668 }

interface Props {
  onOpenVenue: (venueId: number) => void
}

export default function Venues({ onOpenVenue }: Props) {
  const [venues, setVenues] = useState<CatalogVenue[]>([])
  const [loading, setLoading] = useState(true)
  const [view, setView] = useState<'list' | 'map'>('list')
  const [search, setSearch] = useState('')
  const [selectedCuisine, setSelectedCuisine] = useState<string | null>(null)
  const [highlightedId, setHighlightedId] = useState<number | null>(null)
  const mapRef = useRef<HTMLDivElement>(null)
  const leafletMap = useRef<L.Map | null>(null)
  const markersRef = useRef<Map<number, L.Marker>>(new Map())
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    getVenuesCatalog()
      .then(data => { setVenues(data); setLoading(false) })
      .catch(() => setLoading(false))
  }, [])

  // Available cuisines from data
  const availableCuisines = [...new Set(venues.flatMap(v => v.cuisine || []))].filter(Boolean).sort()

  // Filtered venues
  const filtered = venues.filter(v => {
    if (search && !v.name.toLowerCase().includes(search.toLowerCase()) &&
        !(v.address || '').toLowerCase().includes(search.toLowerCase())) return false
    if (selectedCuisine && !(v.cuisine || []).includes(selectedCuisine)) return false
    return true
  })

  const withCoords = filtered.filter(v => v.lat && v.lon)

  // Best rating for display
  const bestRating = (v: CatalogVenue) => {
    if (v.rating_yandex && v.rating_2gis) return Math.max(v.rating_yandex, v.rating_2gis)
    return v.rating_yandex || v.rating_2gis || null
  }

  // Init / update map
  useEffect(() => {
    if (view !== 'map' || !mapRef.current) return

    if (!leafletMap.current) {
      leafletMap.current = L.map(mapRef.current, {
        zoomControl: false,
        attributionControl: false,
      }).setView([KIROV_CENTER.lat, KIROV_CENTER.lon], 13)

      L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
        maxZoom: 19,
      }).addTo(leafletMap.current)

      L.control.zoom({ position: 'bottomright' }).addTo(leafletMap.current)
    }

    // Clear old markers
    markersRef.current.forEach(m => m.remove())
    markersRef.current.clear()

    // Add markers
    withCoords.forEach(v => {
      const isHighlighted = v.id === highlightedId
      const rating = bestRating(v)
      const icon = L.divIcon({
        className: '',
        html: `<div style="
          background: ${isHighlighted ? '#cefc20' : '#262626'};
          color: ${isHighlighted ? '#0e0e0e' : '#ffffff'};
          border: 2px solid ${isHighlighted ? '#cefc20' : '#3a3a3a'};
          border-radius: 20px;
          padding: 4px 10px;
          font-size: 11px;
          font-weight: 700;
          font-family: 'Manrope', sans-serif;
          white-space: nowrap;
          display: flex;
          align-items: center;
          gap: 4px;
          box-shadow: 0 4px 12px rgba(0,0,0,0.5);
          transform: translate(-50%, -100%);
          cursor: pointer;
          transition: all 0.2s;
        ">${rating ? `<span style="color:${isHighlighted ? '#0e0e0e' : '#cefc20'};font-size:10px">★ ${rating}</span>` : ''}${v.name.length > 16 ? v.name.slice(0, 14) + '…' : v.name}</div>`,
        iconSize: [0, 0],
        iconAnchor: [0, 0],
      })
      const marker = L.marker([v.lat!, v.lon!], { icon }).addTo(leafletMap.current!)
      marker.on('click', () => {
        setHighlightedId(v.id)
      })
      markersRef.current.set(v.id, marker)
    })

    // Fit bounds
    if (withCoords.length > 0) {
      const bounds = L.latLngBounds(withCoords.map(v => [v.lat!, v.lon!] as [number, number]))
      leafletMap.current.fitBounds(bounds, { padding: [40, 40] })
    }

  }, [view, filtered.length, highlightedId])

  // Invalidate map size on view switch
  useEffect(() => {
    if (view === 'map' && leafletMap.current) {
      setTimeout(() => leafletMap.current?.invalidateSize(), 100)
    }
  }, [view])

  // Scroll to highlighted venue in bottom sheet
  useEffect(() => {
    if (highlightedId && view === 'map' && listRef.current) {
      const el = listRef.current.querySelector(`[data-venue-id="${highlightedId}"]`)
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' })
    }
  }, [highlightedId, view])

  return (
    <div className="min-h-screen bg-[#0e0e0e] flex flex-col">
      {/* Header */}
      <div className="px-4 pt-6 pb-3">
        <div className="flex items-center justify-between mb-4">
          <h1 className="font-['Manrope'] text-2xl font-bold text-white">
            <span className="text-[#cefc20]">Заведения</span>
          </h1>
          <span className="text-[#ababab] text-sm font-['Inter']">{filtered.length} мест</span>
        </div>

        {/* View toggle */}
        <div className="flex gap-2 mb-4">
          <div className="flex p-1 bg-[#131313] rounded-full w-fit">
            <button
              onClick={() => setView('list')}
              className={`flex items-center gap-1.5 px-5 py-2 rounded-full font-['Manrope'] text-xs font-bold transition-all ${
                view === 'list' ? 'bg-[#cefc20] text-[#506500]' : 'text-[#ababab]'
              }`}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 16 }}>list</span>
              Список
            </button>
            <button
              onClick={() => setView('map')}
              className={`flex items-center gap-1.5 px-5 py-2 rounded-full font-['Manrope'] text-xs font-bold transition-all ${
                view === 'map' ? 'bg-[#cefc20] text-[#506500]' : 'text-[#ababab]'
              }`}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 16 }}>map</span>
              Карта
            </button>
          </div>
        </div>

        {/* Search */}
        <div className="relative mb-3">
          <span className="material-symbols-outlined absolute left-3 top-1/2 -translate-y-1/2 text-[#ababab]" style={{ fontSize: 20 }}>search</span>
          <input
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Поиск по названию или адресу"
            className="w-full bg-[#1a1a1a] border border-[#262626] rounded-xl py-2.5 pl-10 pr-4 text-white text-sm font-['Inter'] placeholder-[#666] focus:border-[#cefc20]/40 focus:outline-none transition-colors"
          />
          {search && (
            <button onClick={() => setSearch('')} className="absolute right-3 top-1/2 -translate-y-1/2 text-[#666]">
              <span className="material-symbols-outlined" style={{ fontSize: 18 }}>close</span>
            </button>
          )}
        </div>

        {/* Cuisine filter */}
        <div className="flex gap-2 overflow-x-auto no-scrollbar -mx-1 px-1 pb-1">
          <button
            onClick={() => setSelectedCuisine(null)}
            className={`whitespace-nowrap px-4 py-1.5 rounded-full text-xs font-bold transition-all shrink-0 ${
              !selectedCuisine
                ? 'bg-[#cefc20] text-[#506500]'
                : 'bg-[#262626] text-[#ababab]'
            }`}
          >
            Все
          </button>
          {availableCuisines.map(c => (
            <button
              key={c}
              onClick={() => setSelectedCuisine(selectedCuisine === c ? null : c)}
              className={`whitespace-nowrap px-4 py-1.5 rounded-full text-xs font-bold transition-all shrink-0 ${
                selectedCuisine === c
                  ? 'bg-[#cefc20] text-[#506500]'
                  : 'bg-[#262626] text-[#ababab]'
              }`}
            >
              {CUISINE_LABELS[c] || c}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="flex justify-center py-12">
          <div className="animate-spin w-8 h-8 border-2 border-[#cefc20] border-t-transparent rounded-full" />
        </div>
      ) : view === 'list' ? (
        /* LIST VIEW */
        <div className="px-4 pb-4 space-y-3">
          {filtered.length === 0 ? (
            <p className="text-center text-[#ababab] py-8 font-['Inter']">Ничего не найдено</p>
          ) : (
            filtered.map(v => (
              <VenueListCard
                key={v.id}
                venue={v}
                rating={bestRating(v)}
                onOpen={() => onOpenVenue(v.id)}
              />
            ))
          )}
        </div>
      ) : (
        /* MAP VIEW */
        <div className="flex-1 relative" style={{ minHeight: 'calc(100vh - 260px)' }}>
          <div ref={mapRef} className="absolute inset-0" />

          {/* Bottom card carousel */}
          {highlightedId && (
            <div
              ref={listRef}
              className="absolute bottom-4 left-0 right-0 z-[1000] px-4"
            >
              {(() => {
                const v = filtered.find(x => x.id === highlightedId)
                if (!v) return null
                return (
                  <div
                    data-venue-id={v.id}
                    className="bg-[#131313]/95 backdrop-blur-xl border border-white/10 rounded-2xl p-4 shadow-[0_8px_32px_rgba(0,0,0,0.6)]"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex-1 min-w-0">
                        <h3 className="font-['Manrope'] font-bold text-white text-base truncate">{v.name}</h3>
                        {v.address && (
                          <p className="text-[#ababab] text-xs mt-0.5 truncate font-['Inter']">{v.address}</p>
                        )}
                        <div className="flex items-center gap-3 mt-2">
                          {bestRating(v) && (
                            <span className="text-[#cefc20] text-xs font-bold">★ {bestRating(v)}</span>
                          )}
                          {v.avg_check && (
                            <span className="text-[#ababab] text-xs">~{v.avg_check} ₽</span>
                          )}
                          {(v.cuisine || []).length > 0 && (
                            <span className="text-[#666] text-xs">{(v.cuisine || []).map(c => CUISINE_LABELS[c] || c).join(', ')}</span>
                          )}
                        </div>
                      </div>
                      <button
                        onClick={() => onOpenVenue(v.id)}
                        className="shrink-0 bg-[#cefc20] text-[#506500] rounded-full w-10 h-10 flex items-center justify-center active:scale-90 transition-transform"
                      >
                        <span className="material-symbols-outlined" style={{ fontSize: 20 }}>arrow_forward</span>
                      </button>
                    </div>
                  </div>
                )
              })()}
            </div>
          )}

          {/* Close highlight btn */}
          {highlightedId && (
            <button
              onClick={() => setHighlightedId(null)}
              className="absolute top-3 right-3 z-[1000] bg-[#131313]/80 backdrop-blur text-white rounded-full w-8 h-8 flex items-center justify-center"
            >
              <span className="material-symbols-outlined" style={{ fontSize: 18 }}>close</span>
            </button>
          )}
        </div>
      )}
    </div>
  )
}


function VenueListCard({ venue, rating, onOpen }: { venue: CatalogVenue; rating: number | null; onOpen: () => void }) {
  return (
    <button
      onClick={onOpen}
      className="w-full bg-[#131313] border border-[#1f1f1f] rounded-2xl p-4 text-left active:scale-[0.98] transition-transform"
    >
      <div className="flex items-start gap-3">
        {/* Icon */}
        <div className="shrink-0 w-11 h-11 rounded-xl bg-[#1a1a1a] border border-[#262626] flex items-center justify-center">
          <span className="material-symbols-outlined text-[#cefc20]" style={{ fontSize: 22 }}>
            {venue.venue_type === 'bar' ? 'local_bar' : venue.venue_type === 'coffee' ? 'local_cafe' : 'restaurant'}
          </span>
        </div>

        <div className="flex-1 min-w-0">
          {/* Title row */}
          <div className="flex items-center gap-2">
            <h3 className="font-['Manrope'] font-bold text-white text-sm truncate">{venue.name}</h3>
            {rating && (
              <span className="shrink-0 text-[#cefc20] text-xs font-bold flex items-center gap-0.5">
                ★ {rating}
              </span>
            )}
          </div>

          {/* Address */}
          {venue.address && (
            <p className="text-[#ababab] text-xs mt-0.5 truncate font-['Inter']">{venue.address}</p>
          )}

          {/* Tags row */}
          <div className="flex items-center gap-2 mt-2 flex-wrap">
            {venue.venue_type && (
              <span className="px-2 py-0.5 rounded-md bg-[#1a1a1a] text-[#ababab] text-[10px] font-semibold uppercase tracking-wider">
                {TYPE_LABELS[venue.venue_type] || venue.venue_type}
              </span>
            )}
            {venue.avg_check && (
              <span className="px-2 py-0.5 rounded-md bg-[#1a1a1a] text-[#ababab] text-[10px] font-semibold">
                ~{venue.avg_check} ₽
              </span>
            )}
            {(venue.cuisine || []).slice(0, 2).map(c => (
              <span key={c} className="px-2 py-0.5 rounded-md bg-[#1a1a1a] text-[#666] text-[10px] font-semibold">
                {CUISINE_LABELS[c] || c}
              </span>
            ))}
          </div>
        </div>

        {/* Arrow */}
        <span className="material-symbols-outlined text-[#3a3a3a] shrink-0 mt-1" style={{ fontSize: 20 }}>chevron_right</span>
      </div>
    </button>
  )
}
