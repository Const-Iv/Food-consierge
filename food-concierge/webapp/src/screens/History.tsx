import { useEffect, useState } from 'react'
import { getHistory } from '../api/client'

interface HistoryItem {
  id: number
  query_text: string
  created_at: string
  response_text?: string
  venues?: Array<{ name: string }>
  venue_names?: string
  choice?: string
}

interface HistoryProps {
  onRepeat: (query: string) => void
}

export default function History({ onRepeat }: HistoryProps) {
  const [items, setItems] = useState<HistoryItem[]>([])
  const [loading, setLoading] = useState(true)
  const [expandedId, setExpandedId] = useState<number | null>(null)

  useEffect(() => {
    getHistory()
      .then((data: { items: HistoryItem[] }) => setItems(data.items || []))
      .catch(() => setItems([]))
      .finally(() => setLoading(false))
  }, [])

  const formatDate = (dateStr: string) => {
    try {
      const d = new Date(dateStr)
      return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
    } catch {
      return dateStr
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-[#180F0B]">
        <div className="animate-spin w-8 h-8 border-2 border-white border-t-transparent rounded-full" />
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#180F0B]">
      <header className="sticky top-0 z-40 bg-[#201612]/80 backdrop-blur-xl border-b border-white/5 px-5 pt-6 pb-4">
        <p className="text-[10px] uppercase tracking-widest text-[#C0392B] mb-1">Консьерж</p>
        <h1 className="font-['Manrope'] text-3xl font-bold text-white">История</h1>
      </header>

      <main className="px-5 pb-24 pt-4">
        {items.length === 0 ? (
          <div className="pt-12 text-center">
            <div className="w-16 h-16 rounded-xl bg-[#201f1f] flex items-center justify-center mx-auto mb-4">
              <span className="material-symbols-outlined text-[#ababab] text-3xl">history</span>
            </div>
            <p className="text-[#ababab] font-medium">Пока нет рекомендаций</p>
            <p className="text-[#ababab] text-sm mt-1">Попробуйте подобрать заведение!</p>
          </div>
        ) : (
          <div className="space-y-3">
            {items.map((item) => (
              <article key={item.id} className="bg-[#201f1f] rounded-xl overflow-hidden">
                <button
                  onClick={() => setExpandedId(expandedId === item.id ? null : item.id)}
                  className="w-full text-left px-5 py-4"
                >
                  <div className="flex justify-between items-start">
                    <div className="flex-1 min-w-0 pr-3">
                      <p className="font-semibold text-white truncate">{item.query_text || 'Запрос'}</p>
                      <p className="text-xs text-[#ababab] mt-0.5">{formatDate(item.created_at)}</p>
                      {item.venue_names && (
                        <p className="text-xs text-[#C0392B] mt-1 truncate">{item.venue_names}</p>
                      )}
                    </div>
                    <span className="material-symbols-outlined text-[#ababab] shrink-0">
                      {expandedId === item.id ? 'expand_less' : 'expand_more'}
                    </span>
                  </div>
                </button>

                {expandedId === item.id && (
                  <div className="px-5 pb-5 border-t border-[#262626]">
                    {item.response_text && (
                      <p className="text-sm text-[#ababab] mt-4 whitespace-pre-wrap leading-relaxed mb-4">
                        {item.response_text}
                      </p>
                    )}
                    {item.choice && (
                      <p className="text-xs text-[#C0392B] mb-3">Выбор: {item.choice}</p>
                    )}
                    <button
                      onClick={() => onRepeat(item.query_text)}
                      className="px-6 py-2.5 bg-gradient-to-b from-[#9B2335] to-[#6B1015] text-white rounded-full text-sm font-semibold active:scale-95 transition-transform"
                    >
                      Повторить
                    </button>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </main>
    </div>
  )
}
