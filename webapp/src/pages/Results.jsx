import { useState, useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import BottomNav from '../components/BottomNav'
import Chip from '../components/Chip'
import VenueCard from '../components/VenueCard'
import Icon from '../components/Icon'
import { getRecommendations } from '../api'

export default function Results() {
  const location = useLocation()
  const params = location.state || {}

  const [cards, setCards] = useState([])
  const [contextChips, setContextChips] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    async function fetch() {
      try {
        // Default: Kirov city center
        const data = await getRecommendations({
          query: params.query || 'посоветуй что поесть',
          lat: params.lat || 58.6035,
          lon: params.lon || 49.6668,
          budgetMax: params.budgetMax,
        })
        setCards(data.cards)
        setContextChips(data.context_chips)
      } catch (e) {
        setError(e.message)
      } finally {
        setLoading(false)
      }
    }
    fetch()
  }, [])

  return (
    <div className="min-h-screen pb-32 bg-surface">
      {/* Header */}
      <header className="sticky top-0 z-40 pt-6 pb-4 px-6 bg-surface">
        <h1 className="font-headline font-bold text-3xl tracking-tight text-primary mb-1">
          {loading ? 'Ищем варианты...' : `${cards.length} ${cards.length === 1 ? 'вариант' : 'варианта'} рядом`}
        </h1>
        {!loading && cards.length > 0 && (
          <p className="text-on-surface-variant text-base opacity-80">
            Подобрано под ваш запрос
          </p>
        )}
        {contextChips.length > 0 && (
          <div className="flex flex-wrap gap-2 mt-4">
            {contextChips.map((label) => (
              <Chip key={label} label={label} variant="context" />
            ))}
          </div>
        )}
      </header>

      <main className="px-6 space-y-6 mt-4">
        {/* Loading */}
        {loading && (
          <div className="space-y-6">
            {[1, 2, 3].map((i) => (
              <div key={i} className="bg-surface-low rounded-2xl h-64 animate-pulse shadow-ambient" />
            ))}
          </div>
        )}

        {/* Error */}
        {error && (
          <div className="bg-error-container/50 rounded-2xl p-6 text-center">
            <Icon name="error" className="text-on-error-container text-3xl mb-2" />
            <p className="text-on-error-container">Не удалось загрузить рекомендации</p>
            <p className="text-sm text-on-error-container/70 mt-1">{error}</p>
          </div>
        )}

        {/* Empty state */}
        {!loading && !error && cards.length === 0 && (
          <div className="text-center py-12">
            <Icon name="search_off" className="text-on-surface-variant/40 text-5xl mb-4" />
            <p className="text-on-surface-variant text-lg">
              Рядом не нашлось подходящих вариантов
            </p>
            <p className="text-on-surface-variant/60 text-sm mt-2">
              Попробуйте изменить параметры поиска
            </p>
          </div>
        )}

        {/* Cards */}
        {cards.map((card) => (
          <VenueCard key={card.id} venue={card} />
        ))}
      </main>

      <BottomNav />
    </div>
  )
}
