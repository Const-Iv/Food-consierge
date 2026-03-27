interface ResultsProps {
  responseText: string
  venuesCount: number
  venues?: Array<{ id?: number; name: string; address?: string; cuisine?: string }>
  onBack: () => void
  onOpenVenue?: (venueId: number, fitExplanation?: string) => void
  onOpenFeedback?: (venueName: string) => void
}

export default function Results({ responseText, venuesCount, venues, onBack, onOpenVenue, onOpenFeedback }: ResultsProps) {
  return (
    <div className="p-4 pb-20">
      <button onClick={onBack} className="text-[#9f402d] mb-4">&larr; Назад</button>
      <h2 className="text-lg font-bold mb-2">
        {venuesCount >= 3 ? 'Подходящие варианты' : `Нашёл ${venuesCount} вариантов`}
      </h2>
      <div className="bg-white rounded-lg shadow p-4 whitespace-pre-wrap text-sm leading-relaxed">
        {responseText}
      </div>

      {/* Venue cards */}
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

      {venuesCount < 3 && (
        <p className="text-sm text-gray-500 mt-4">Для большего выбора попробуй другой запрос</p>
      )}
    </div>
  )
}
