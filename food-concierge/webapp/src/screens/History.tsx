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

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin w-8 h-8 border-4 border-[var(--terracotta)] border-t-transparent rounded-full" />
      </div>
    )
  }

  if (items.length === 0) {
    return (
      <div className="p-4">
        <h1 className="text-xl font-bold mb-4">История</h1>
        <p className="text-gray-500">Пока нет рекомендаций. Попробуйте подобрать заведение!</p>
      </div>
    )
  }

  const formatDate = (dateStr: string) => {
    try {
      const d = new Date(dateStr)
      return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
    } catch {
      return dateStr
    }
  }

  return (
    <div className="p-4 pb-24">
      <h1 className="text-xl font-bold mb-4">История</h1>

      <div className="space-y-3">
        {items.map((item) => (
          <div key={item.id} className="bg-white rounded-lg shadow-sm p-3">
            <button
              onClick={() => setExpandedId(expandedId === item.id ? null : item.id)}
              className="w-full text-left"
            >
              <div className="flex justify-between items-start">
                <div className="flex-1 min-w-0">
                  <p className="font-medium text-sm truncate">{item.query_text || 'Запрос'}</p>
                  <p className="text-xs text-gray-400 mt-0.5">{formatDate(item.created_at)}</p>
                  {item.venue_names && (
                    <p className="text-xs text-gray-500 mt-1 truncate">{item.venue_names}</p>
                  )}
                </div>
                <span className="text-gray-400 text-sm ml-2">{expandedId === item.id ? '−' : '+'}</span>
              </div>
            </button>

            {expandedId === item.id && (
              <div className="mt-3 pt-3 border-t border-gray-100">
                {item.response_text && (
                  <p className="text-sm text-gray-600 whitespace-pre-wrap mb-3">{item.response_text}</p>
                )}
                {item.choice && (
                  <p className="text-xs text-gray-500 mb-2">Выбор: {item.choice}</p>
                )}
                <button
                  onClick={() => onRepeat(item.query_text)}
                  className="px-4 py-2 bg-[var(--terracotta)] text-white rounded-lg text-sm font-medium"
                >
                  Повторить запрос
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
