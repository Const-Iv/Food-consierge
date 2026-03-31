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
      <div className="flex items-center justify-center min-h-screen bg-[#181210]">
        <div className="animate-spin w-8 h-8 border-2 border-[#e6c097] border-t-transparent rounded-full" />
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#181210]">
      <header className="sticky top-0 z-40 glass-nav border-b border-[#4f453c]/30 px-5 pt-6 pb-4">
        <p className="text-[10px] uppercase tracking-widest text-[#e6c097] mb-1">Консьерж</p>
        <h1 className="font-['Noto_Serif'] text-3xl font-bold text-[#ede0dc]">История</h1>
      </header>

      <main className="px-5 pb-32 pt-4">
        {items.length === 0 ? (
          <div className="pt-12 text-center">
            <div className="w-16 h-16 rounded-xl bg-[#251e1c] flex items-center justify-center mx-auto mb-4">
              <span className="material-symbols-outlined text-[#9b8f83] text-3xl">history</span>
            </div>
            <p className="text-[#d2c4b8] font-medium">Пока нет рекомендаций</p>
            <p className="text-[#9b8f83] text-sm mt-1">Попробуйте подобрать заведение!</p>
          </div>
        ) : (
          <div className="space-y-3">
            {items.map((item) => (
              <article key={item.id} className="bg-[#251e1c] rounded-xl overflow-hidden">
                <button
                  onClick={() => setExpandedId(expandedId === item.id ? null : item.id)}
                  className="w-full text-left px-5 py-4"
                >
                  <div className="flex justify-between items-start">
                    <div className="flex-1 min-w-0 pr-3">
                      <p className="font-semibold text-[#ede0dc] truncate">{item.query_text || 'Запрос'}</p>
                      <p className="text-xs text-[#9b8f83] mt-0.5">{formatDate(item.created_at)}</p>
                      {item.venue_names && (
                        <p className="text-xs text-[#e6c097] mt-1 truncate">{item.venue_names}</p>
                      )}
                    </div>
                    <span className="material-symbols-outlined text-[#9b8f83] shrink-0">
                      {expandedId === item.id ? 'expand_less' : 'expand_more'}
                    </span>
                  </div>
                </button>

                {expandedId === item.id && (
                  <div className="px-5 pb-5 border-t border-[#4f453c]/30">
                    {item.response_text && (
                      <p className="text-sm text-[#d2c4b8] mt-4 whitespace-pre-wrap leading-relaxed mb-4">
                        {item.response_text}
                      </p>
                    )}
                    {item.choice && (
                      <p className="text-xs text-[#e6c097] mb-3">Выбор: {item.choice}</p>
                    )}
                    <button
                      onClick={() => onRepeat(item.query_text)}
                      className="px-6 py-2.5 bg-[#e6c097] text-[#432b0e] rounded-lg text-sm font-semibold active:scale-95 transition-transform"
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
