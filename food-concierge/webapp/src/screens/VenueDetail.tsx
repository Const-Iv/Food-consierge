import { useEffect, useState } from 'react'
import { getVenue } from '../api/client'

interface Dish {
  id: number
  name: string
  category: string | null
  price: number | null
  kcal: number | null
  protein: number | null
  fat: number | null
  carbs: number | null
  allergens: string | null
  description: string | null
}

interface VenueData {
  id: number
  name: string
  address: string | null
  phone: string | null
  cuisine: string | null
  avg_check: number | null
  eta_minutes: number | null
  cta_type: string | null
  cta_url: string | null
  fit_explanation?: string
  risk_notes?: string
  tags?: string
  dishes: Dish[]
}

interface VenueDetailProps {
  venueId: number
  fitExplanation?: string
  onBack: () => void
}

export default function VenueDetail({ venueId, fitExplanation, onBack }: VenueDetailProps) {
  const [venue, setVenue] = useState<VenueData | null>(null)
  const [loading, setLoading] = useState(true)
  const [expandedCategories, setExpandedCategories] = useState<Set<string>>(new Set())

  useEffect(() => {
    getVenue(venueId)
      .then((data: VenueData) => {
        setVenue(data)
        // Auto-expand first 2 categories
        const cats = [...new Set(data.dishes.map((d: Dish) => d.category || 'Без категории'))]
        setExpandedCategories(new Set(cats.slice(0, 2)))
      })
      .catch(() => setVenue(null))
      .finally(() => setLoading(false))
  }, [venueId])

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin w-8 h-8 border-4 border-[var(--terracotta)] border-t-transparent rounded-full" />
      </div>
    )
  }

  if (!venue) {
    return (
      <div className="p-4">
        <button onClick={onBack} className="text-[var(--terracotta)] mb-4">&larr; Назад</button>
        <p className="text-gray-500">Заведение не найдено</p>
      </div>
    )
  }

  // Group dishes by category
  const categories = new Map<string, Dish[]>()
  for (const dish of venue.dishes) {
    const cat = dish.category || 'Без категории'
    if (!categories.has(cat)) categories.set(cat, [])
    categories.get(cat)!.push(dish)
  }

  const toggleCategory = (cat: string) => {
    setExpandedCategories((prev) => {
      const next = new Set(prev)
      if (next.has(cat)) next.delete(cat)
      else next.add(cat)
      return next
    })
  }

  const parseTags = (tags: string | undefined): string[] => {
    if (!tags) return []
    try { return JSON.parse(tags) }
    catch { return tags.split(',').map((t: string) => t.trim()).filter(Boolean) }
  }

  const tagsList = parseTags(venue.tags)

  return (
    <div className="p-4 pb-20">
      {/* Back */}
      <button onClick={onBack} className="text-[var(--terracotta)] mb-4">&larr; Назад</button>

      {/* Header */}
      <div className="mb-4">
        <h1 className="text-xl font-bold">{venue.name}</h1>
        <div className="flex items-center gap-3 text-sm text-gray-600 mt-1">
          {venue.eta_minutes && <span>{venue.eta_minutes} мин</span>}
          {venue.cuisine && <span>{venue.cuisine}</span>}
          {venue.avg_check && <span>~{venue.avg_check}₽</span>}
        </div>
        {venue.address && <p className="text-sm text-gray-500 mt-1">{venue.address}</p>}
        <div className="flex gap-2 mt-3">
          {venue.phone && (
            <a href={`tel:${venue.phone}`} className="px-4 py-2 bg-gray-100 rounded-lg text-sm">
              Позвонить
            </a>
          )}
          {venue.cta_url && (
            <a
              href={venue.cta_url}
              target="_blank"
              rel="noopener noreferrer"
              className="px-4 py-2 bg-[var(--terracotta)] text-white rounded-lg text-sm font-medium"
            >
              {venue.cta_type === 'booking' ? 'Забронировать' : 'Перейти'}
            </a>
          )}
        </div>
      </div>

      {/* Why chosen */}
      {fitExplanation && (
        <div className="bg-green-50 border border-green-200 rounded-lg p-3 mb-4">
          <p className="text-sm font-medium text-green-800 mb-1">Почему подходит</p>
          <p className="text-sm text-green-700">{fitExplanation}</p>
        </div>
      )}

      {/* Risk notes */}
      {venue.risk_notes && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 mb-4">
          <p className="text-sm font-medium text-amber-800 mb-1">Что уточнить</p>
          <p className="text-sm text-amber-700">{venue.risk_notes}</p>
        </div>
      )}

      {/* Tags */}
      {tagsList.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-4">
          {tagsList.map((tag) => (
            <span key={tag} className="px-2 py-1 bg-[var(--cream)] border border-[var(--amber)] rounded-full text-xs">
              {tag}
            </span>
          ))}
        </div>
      )}

      {/* Dishes by category */}
      {categories.size > 0 && (
        <div>
          <h2 className="text-lg font-bold mb-3">Меню</h2>
          {[...categories.entries()].map(([cat, dishes]) => (
            <div key={cat} className="mb-3">
              <button
                onClick={() => toggleCategory(cat)}
                className="w-full flex justify-between items-center py-2 font-medium text-left"
              >
                <span>{cat} ({dishes.length})</span>
                <span className="text-gray-400">{expandedCategories.has(cat) ? '−' : '+'}</span>
              </button>
              {expandedCategories.has(cat) && (
                <div className="space-y-2">
                  {dishes.map((dish) => (
                    <div key={dish.id} className="bg-white rounded-lg p-3 shadow-sm">
                      <div className="flex justify-between items-start">
                        <span className="font-medium text-sm">{dish.name}</span>
                        {dish.price != null && (
                          <span className="text-sm text-[var(--terracotta)] font-medium ml-2 shrink-0">
                            {dish.price}₽
                          </span>
                        )}
                      </div>
                      {dish.description && (
                        <p className="text-xs text-gray-500 mt-1">{dish.description}</p>
                      )}
                      {(dish.kcal != null || dish.protein != null) && (
                        <div className="flex gap-3 text-xs text-gray-400 mt-1">
                          {dish.kcal != null && <span>{dish.kcal} ккал</span>}
                          {dish.protein != null && <span>Б {dish.protein}</span>}
                          {dish.fat != null && <span>Ж {dish.fat}</span>}
                          {dish.carbs != null && <span>У {dish.carbs}</span>}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
