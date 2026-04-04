import { useState, useEffect } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import BottomNav from '../components/BottomNav'
import { getRecommendations } from '../api'

export default function Results() {
  const location = useLocation()
  const navigate = useNavigate()
  const params = location.state || {}

  const [cards, setCards] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [saveDismissed, setSaveDismissed] = useState(false)

  const showSaveBanner =
    !localStorage.getItem('fc_onboarded') &&
    !localStorage.getItem('fc_save_dismissed') &&
    !saveDismissed

  useEffect(() => {
    async function fetch() {
      try {
        const data = await getRecommendations({
          query: params.query || 'посоветуй что поесть',
          lat: params.lat || 58.6035,
          lon: params.lon || 49.6668,
          budgetMax: params.budgetMax,
        })
        setCards(data.cards)
      } catch (e) {
        setError(e.message)
      } finally {
        setLoading(false)
      }
    }
    fetch()
  }, [])

  return (
    <div className="min-h-screen bg-surface pb-36">
      {/* Header */}
      <header className="bg-surface flex justify-between items-center w-full px-6 py-4 sticky top-0 z-50 shadow-[0_2px_8px_rgba(29,29,3,0.04)]">
        <button onClick={() => navigate(-1)} className="p-2 hover:bg-surface-container rounded-full transition-colors">
          <span className="material-symbols-outlined text-primary">arrow_back</span>
        </button>
        <h1 className="font-headline font-bold text-xl tracking-tight text-primary">Тур-де-Кафе</h1>
        <button onClick={() => navigate('/clarifier')} className="text-primary active:scale-95">
          <span className="material-symbols-outlined">tune</span>
        </button>
      </header>

      <main className="px-6 pt-4 max-w-md mx-auto">
        {/* Hero */}
        <section className="mb-8">
          <h2 className="text-4xl font-bold text-on-background mb-2">
            {loading ? 'Подбираем...' : cards.length > 0 ? `${cards.length} варианта рядом` : 'Нет вариантов'}
          </h2>
          {!loading && cards.length > 0 && (
            <p className="text-on-surface-variant text-lg leading-relaxed">Подобрано под ваш запрос</p>
          )}
        </section>

        {/* Loading skeletons */}
        {loading && (
          <div className="space-y-11">
            {[1, 2, 3].map((i) => (
              <div key={i} className="bg-surface-container-low rounded-[1rem] overflow-hidden shadow-[0_8px_32px_rgba(29,29,3,0.04)]">
                <div className="h-48 bg-surface-container-highest animate-pulse" />
                <div className="p-6 space-y-3">
                  <div className="h-6 bg-surface-container-highest rounded animate-pulse w-1/2" />
                  <div className="h-4 bg-surface-container rounded animate-pulse w-3/4" />
                  <div className="h-20 bg-surface-container rounded-[1rem] animate-pulse" />
                  <div className="h-12 bg-surface-container-highest rounded-full animate-pulse" />
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Error */}
        {error && (
          <div className="bg-error-container/50 rounded-[1rem] p-6 text-center">
            <span className="material-symbols-outlined text-on-error-container text-3xl mb-2 block">error</span>
            <p className="text-on-error-container font-semibold">Не удалось загрузить рекомендации</p>
            <p className="text-sm text-on-error-container/70 mt-1">{error}</p>
            <button
              onClick={() => navigate(-1)}
              className="mt-4 px-6 py-3 bg-primary text-on-primary rounded-full font-semibold"
            >
              Назад
            </button>
          </div>
        )}

        {/* Empty */}
        {!loading && !error && cards.length === 0 && (
          <div className="text-center py-12">
            <span className="material-symbols-outlined text-on-surface-variant/40 text-5xl mb-4 block">search_off</span>
            <p className="text-on-surface-variant text-lg">Рядом не нашлось подходящих вариантов</p>
            <p className="text-on-surface-variant/60 text-sm mt-2">Попробуйте изменить параметры</p>
            <button
              onClick={() => navigate('/clarifier')}
              className="mt-6 px-8 py-4 bg-primary text-on-primary rounded-full font-bold"
            >
              Изменить запрос
            </button>
          </div>
        )}

        {/* Cards */}
        {!loading && cards.length > 0 && (
          <div className="space-y-11">
            {cards.map((card) => (
              <article
                key={card.venue_id}
                className="bg-surface-container-low rounded-[1rem] overflow-hidden flex flex-col shadow-[0_8px_32px_rgba(29,29,3,0.04)]"
              >
                {/* Photo or placeholder */}
                <div className="relative h-48 bg-gradient-to-br from-primary-fixed to-secondary-fixed">
                  {card.photo ? (
                    <img src={card.photo} alt={card.name} className="w-full h-full object-cover" />
                  ) : (
                    <div className="absolute inset-0 flex items-center justify-center">
                      <span className="material-symbols-outlined text-8xl text-primary/20">restaurant</span>
                    </div>
                  )}
                  {card.confidence_level && (
                    <div className="absolute top-4 left-4">
                      <span className="bg-secondary-container text-on-secondary-container text-[10px] font-bold uppercase tracking-widest px-3 py-1 rounded-full flex items-center gap-1">
                        <span className="material-symbols-outlined text-[14px]" style={{ fontVariationSettings: "'FILL' 1" }}>verified</span>
                        {card.relationship_label || card.confidence_level}
                      </span>
                    </div>
                  )}
                </div>

                <div className="p-6">
                  <div className="mb-3">
                    <h3 className="text-2xl font-bold text-on-surface">{card.name}</h3>
                    <p className="text-secondary font-semibold">
                      {[
                        card.cuisine,
                        card.eta_minutes ? `${card.eta_minutes} мин` : null,
                        card.avg_check ? `~${card.avg_check}₽` : null,
                      ].filter(Boolean).join(' · ')}
                    </p>
                  </div>

                  {/* Matched dishes — что нашлось по запросу */}
                  {(card.matched_dishes?.length > 0 || card.avg_price_by_category) && (
                    <div className="bg-surface-container-highest/40 rounded-[1rem] p-4 mb-4">
                      <p className="text-xs font-bold text-on-surface-variant uppercase tracking-widest mb-2">
                        Найдено по запросу
                      </p>
                      {card.matched_dishes?.length > 0 ? (
                        <div className="space-y-1">
                          {card.matched_dishes.map((dish, i) => (
                            <div key={i} className="flex justify-between items-baseline">
                              <span className="text-sm text-on-surface">{dish.name}</span>
                              {dish.price != null && (
                                <span className="text-sm font-semibold text-on-surface ml-2 shrink-0">
                                  {dish.price} ₽
                                </span>
                              )}
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="text-sm text-on-surface-variant">
                          Средний чек по категории ~{card.avg_price_by_category} ₽
                        </p>
                      )}
                    </div>
                  )}

                  {card.fit_bullets?.length > 0 && (
                    <div className="bg-surface-container-highest/40 p-4 rounded-[1rem] mb-4 italic text-on-surface-variant text-sm leading-relaxed">
                      "{card.fit_bullets[0]}"
                    </div>
                  )}

                  {card.menu_options?.length > 0 && (
                    <div className="space-y-4 mb-6">
                      {card.menu_options.slice(0, 2).map((opt, i) => (
                        <div key={i}>
                          <p className="font-bold text-on-surface mb-1">{opt.role_label}</p>
                          <div className="space-y-0.5">
                            {opt.items?.map((item, j) => (
                              <div key={j} className="flex justify-between items-baseline">
                                <span className="text-sm text-on-surface-variant">{item.name}</span>
                                {item.price != null && item.price > 0 && (
                                  <span className="text-sm text-on-surface-variant ml-2 shrink-0">
                                    {Math.round(item.price)} ₽
                                  </span>
                                )}
                              </div>
                            ))}
                            {opt.total_price != null && (
                              <>
                                <div className="border-t border-outline-variant my-1" />
                                <div className="flex justify-between items-baseline">
                                  <span className="text-sm font-semibold text-on-surface">Итого</span>
                                  <span className="text-sm font-semibold text-on-surface">
                                    {Math.round(opt.total_price)} ₽
                                  </span>
                                </div>
                              </>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {card.risk_note && (
                    <div className="bg-error-container/40 px-4 py-2 rounded-full text-sm text-on-error-container mb-4 flex items-center gap-2">
                      <span className="material-symbols-outlined text-sm">warning</span>
                      {card.risk_note}
                    </div>
                  )}

                  <div className="space-y-3">
                    <button
                      onClick={() => navigate(`/venue/${card.venue_id}`, { state: { card } })}
                      className="w-full py-4 bg-primary text-on-primary font-bold rounded-full text-center hover:opacity-90 active:scale-95 transition-all text-sm"
                    >
                      Подробнее
                    </button>
                    <div className="flex gap-2">
                      {(card.url_2gis || card.maps_url) && (
                        <a
                          href={card.url_2gis || card.maps_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="flex-1 py-3 bg-primary text-on-primary font-bold rounded-full text-center active:scale-95 text-sm flex items-center justify-center gap-1"
                        >
                          <span className="material-symbols-outlined text-sm">map</span>
                          2ГИС
                        </a>
                      )}
                      {card.url_yandex && (
                        <a
                          href={card.url_yandex}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="flex-1 py-3 border-2 border-primary text-primary font-bold rounded-full text-center active:scale-95 text-sm flex items-center justify-center gap-1"
                        >
                          <span className="material-symbols-outlined text-sm">travel_explore</span>
                          Я.Карты
                        </a>
                      )}
                      {card.phone && (
                        <button
                          onClick={() => window.location.href = `tel:${card.phone}`}
                          className="flex-1 py-3 bg-surface-container text-on-surface font-bold rounded-full text-center active:scale-95 text-sm flex items-center justify-center gap-1 cursor-pointer"
                        >
                          <span className="material-symbols-outlined text-sm">call</span>
                          Звонок
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}

        {/* Save Settings CTA */}
        {!loading && !error && cards.length > 0 && showSaveBanner && (
          <div className="mt-8 bg-gradient-to-r from-primary-fixed to-secondary-fixed rounded-[1rem] p-6 shadow-[0_4px_24px_rgba(29,29,3,0.08)]">
            <h3 className="font-headline text-xl font-bold text-on-primary-fixed mb-1">
              Сохранить настройки?
            </h3>
            <p className="text-on-primary-fixed/70 text-sm mb-4">
              Рекомендации станут точнее
            </p>
            <div className="flex gap-3">
              <button
                onClick={() => navigate('/onboarding/save')}
                className="flex-1 py-3 bg-primary text-on-primary font-bold rounded-full text-sm active:scale-95 transition-all"
              >
                Сохранить
              </button>
              <button
                onClick={() => {
                  localStorage.setItem('fc_save_dismissed', 'true')
                  setSaveDismissed(true)
                }}
                className="flex-1 py-3 border-2 border-on-primary-fixed/30 text-on-primary-fixed font-bold rounded-full text-sm active:scale-95 transition-all"
              >
                Позже
              </button>
            </div>
          </div>
        )}
      </main>

      <BottomNav />
    </div>
  )
}
