import { useEffect, useState } from 'react'
import { getLunchVenues, type LunchVenue } from '../api/client'

interface Props {
  onOpenVenue?: (venueId: number) => void
}

export default function Lunches({ onOpenVenue }: Props) {
  const [venues, setVenues] = useState<LunchVenue[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getLunchVenues()
      .then(data => { setVenues(data); setLoading(false) })
      .catch(() => setLoading(false))
  }, [])

  return (
    <div className="min-h-screen bg-[#180F0B] px-4 pt-6 pb-4">
      {/* Header */}
      <div className="flex items-center gap-3 mb-2">
        <h2 className="text-4xl font-['Manrope'] font-extrabold text-white tracking-tight">ЛАНЧИ</h2>
      </div>
      <p className="text-[#ababab] text-sm mb-5">Бизнес-ланч в заведениях города</p>

      {loading ? (
        <div className="flex justify-center py-12">
          <div className="animate-spin w-8 h-8 border-2 border-[#C0392B] border-t-transparent rounded-full" />
        </div>
      ) : venues.length === 0 ? (
        <p className="text-center text-[#ababab] py-8">Нет данных</p>
      ) : (
        <div className="space-y-3">
          {venues.map(v => (
            <LunchCard key={v.id} venue={v} onOpen={onOpenVenue} />
          ))}
        </div>
      )}
    </div>
  )
}

function LunchCard({ venue: v, onOpen }: { venue: LunchVenue; onOpen?: (id: number) => void }) {
  const hasTime = v.lunch_time_from || v.lunch_time_to
  const timeStr = hasTime
    ? [v.lunch_time_from, v.lunch_time_to].filter(Boolean).join('–')
    : null

  return (
    <div
      className="bg-[#201f1f] rounded-xl overflow-hidden"
      style={{ borderLeft: '3px solid #e6c097' }}
    >
      {v.photo_url && (
        <div className="relative h-32 overflow-hidden">
          <img
            src={v.photo_url}
            alt=""
            className="w-full h-full object-cover"
            loading="lazy"
            onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }}
          />
          <div className="absolute inset-0 bg-gradient-to-t from-black/70 to-transparent" />
        </div>
      )}

      <div className="p-3">
        <div className="flex items-start justify-between gap-2">
          <div className="flex-1 min-w-0">
            <button
              onClick={() => onOpen?.(v.id)}
              className="text-white font-semibold text-sm hover:text-[#e6c097] transition-colors text-left"
            >
              {v.name}
            </button>
            {v.cuisine && (
              <p className="text-[#ababab] text-xs mt-0.5">{v.cuisine}</p>
            )}
          </div>

          {v.lunch_price && (
            <div className="shrink-0 text-right">
              <span className="text-[#e6c097] font-bold text-base">{v.lunch_price}₽</span>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-2">
          {timeStr && (
            <span className="text-[#ababab] text-xs flex items-center gap-1">
              <span className="material-symbols-outlined" style={{ fontSize: 13 }}>schedule</span>
              {timeStr}
            </span>
          )}
          {v.address && (
            <span className="text-[#ababab] text-xs flex items-center gap-1 truncate">
              <span className="material-symbols-outlined" style={{ fontSize: 13 }}>location_on</span>
              <span className="truncate">{v.address.replace(', Киров', '').replace('Киров, ', '')}</span>
            </span>
          )}
        </div>

        {v.lunch_description && (
          <p className="text-[#ababab] text-xs mt-2 leading-relaxed">{v.lunch_description}</p>
        )}
      </div>
    </div>
  )
}
