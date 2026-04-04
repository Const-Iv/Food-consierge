import { useState } from 'react'
import { useParams, useNavigate, useLocation } from 'react-router-dom'
import { submitFeedback } from '../api'

const ratingOptions = [
  {
    value: 'excellent',
    label: 'Идеально',
    subLabel: 'Именно то, что хотел(а)',
    icon: 'sentiment_very_satisfied',
    selectedBg: 'bg-secondary-container',
    selectedText: 'text-on-secondary-container',
    selectedRing: 'ring-secondary',
  },
  {
    value: 'ok',
    label: 'Не совсем то',
    subLabel: 'Хорошо, но не совсем моё',
    icon: 'sentiment_neutral',
    selectedBg: 'bg-amber-100',
    selectedText: 'text-amber-900',
    selectedRing: 'ring-amber-400',
  },
  {
    value: 'bad',
    label: 'Не понравилось',
    subLabel: 'Сегодня мимо цели',
    icon: 'sentiment_dissatisfied',
    selectedBg: 'bg-error-container',
    selectedText: 'text-on-error-container',
    selectedRing: 'ring-error',
  },
]

export default function Feedback() {
  const { id } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const venueName = location.state?.venueName || 'заведение'

  const [rating, setRating] = useState(null)
  const [comment, setComment] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async () => {
    if (rating === null) return
    setLoading(true)
    try {
      await submitFeedback({
        venue_id: parseInt(id) || 0,
        overall: rating,
        accuracy: rating === 'excellent' ? 'exact' : 'missed',
        choice: rating !== 'bad' ? 'option_1' : 'did_not_go',
      })
      setSubmitted(true)
    } catch {
      setSubmitted(true)
    } finally {
      setLoading(false)
    }
  }

  if (submitted) {
    return (
      <div className="min-h-screen bg-surface flex flex-col items-center justify-center px-6 text-center">
        <div className="w-24 h-24 bg-secondary-container rounded-full flex items-center justify-center mb-6">
          <span className="material-symbols-outlined text-5xl text-on-secondary-container" style={{ fontVariationSettings: "'FILL' 1" }}>
            check_circle
          </span>
        </div>
        <h2 className="font-headline text-3xl font-bold text-on-background mb-3">Спасибо!</h2>
        <p className="text-on-surface-variant text-lg mb-8">
          Ваш отзыв помогает делать рекомендации точнее.
        </p>
        <button
          onClick={() => navigate('/')}
          className="px-10 py-4 bg-primary text-on-primary font-bold rounded-full shadow-[0_8px_32px_rgba(159,64,45,0.3)] active:scale-95"
        >
          На главную
        </button>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-surface flex flex-col">
      {/* Hero section */}
      <div className="relative bg-gradient-to-br from-primary-fixed/30 to-secondary-fixed/30 px-6 pt-4 pb-8">
        {/* Top bar */}
        <div className="flex justify-between items-center mb-8">
          <button onClick={() => navigate(-1)} className="p-2 -ml-2 hover:bg-white/20 rounded-full transition-colors">
            <span className="material-symbols-outlined text-on-surface">arrow_back</span>
          </button>
          <div className="w-10 h-10 bg-primary-container rounded-full flex items-center justify-center">
            <span className="material-symbols-outlined text-on-primary-container text-xl">person</span>
          </div>
        </div>
        {/* Venue info */}
        <div className="text-center">
          <h1 className="font-headline text-2xl font-bold text-on-background mb-1">{venueName}</h1>
          <p className="text-on-surface-variant text-sm">Ваш последний визит</p>
        </div>
      </div>

      {/* Main content */}
      <main className="flex-1 px-6 pt-8 pb-32 max-w-md mx-auto w-full">
        <h2 className="font-headline text-2xl font-bold text-on-background text-center mb-2">
          Как всё прошло?
        </h2>
        <p className="text-on-surface-variant text-sm text-center mb-6">Это поможет подбирать ещё точнее</p>

        {/* Emoji reaction cards */}
        <div className="flex gap-3 mb-8">
          {ratingOptions.map((opt) => {
            const isSelected = rating === opt.value
            return (
              <button
                key={opt.value}
                onClick={() => setRating(opt.value)}
                className={`flex-1 flex flex-col items-center justify-center py-6 px-2 rounded-2xl transition-all duration-200 active:scale-95 ${
                  isSelected
                    ? `${opt.selectedBg} ${opt.selectedText} ring-2 ${opt.selectedRing} shadow-lg scale-[1.03]`
                    : 'bg-surface-container-low text-on-surface-variant hover:bg-surface-container'
                }`}
              >
                <span
                  className="material-symbols-outlined text-5xl mb-3"
                  style={isSelected ? { fontVariationSettings: "'FILL' 1" } : {}}
                >
                  {opt.icon}
                </span>
                <span className="text-xs font-semibold leading-tight text-center">{opt.label}</span>
                <span className={`text-[10px] leading-tight text-center mt-1 ${isSelected ? 'opacity-80' : 'text-on-surface-variant'}`}>{opt.subLabel}</span>
              </button>
            )
          })}
        </div>

        {/* Optional comment textarea (shows after selecting rating) */}
        {rating !== null && (
          <div className="mb-8 animate-[fadeIn_0.3s_ease-out]">
            <h3 className="font-headline text-lg text-on-surface mb-3">Что можно улучшить?</h3>
            <textarea
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="Расскажите подробнее..."
              rows={3}
              className="w-full bg-surface-container-low rounded-2xl p-4 text-on-surface placeholder:text-on-surface-variant/50 resize-none outline-none focus:ring-2 focus:ring-primary/30 text-sm leading-relaxed"
            />
          </div>
        )}

        {/* Submit button */}
        <button
          onClick={handleSubmit}
          disabled={rating === null || loading}
          className={`w-full py-5 font-bold rounded-full text-lg flex items-center justify-center gap-3 transition-all ${
            rating !== null
              ? 'bg-gradient-to-r from-primary to-primary-container text-on-primary shadow-[0_8px_32px_rgba(159,64,45,0.3)] active:scale-95'
              : 'bg-surface-container-highest text-on-surface-variant'
          }`}
        >
          {loading ? 'Отправляем...' : 'Отправить отзыв'}
          {!loading && <span className="material-symbols-outlined">send</span>}
        </button>
      </main>
    </div>
  )
}
