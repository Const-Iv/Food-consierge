import { useState } from 'react'
import { useParams, useNavigate, useLocation } from 'react-router-dom'
import { submitFeedback } from '../api'

const ratingOptions = [
  { value: 'bad',       label: 'Плохо',    icon: 'sentiment_dissatisfied' },
  { value: 'ok',        label: 'Нормально', icon: 'sentiment_neutral' },
  { value: 'excellent', label: 'Отлично',  icon: 'sentiment_very_satisfied' },
]

export default function Feedback() {
  const { id } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const venueName = location.state?.venueName || 'заведение'

  const [rating, setRating] = useState(null)
  const [visited, setVisited] = useState(null)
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
        accuracy: visited ? 'exact' : 'missed',
        choice: visited ? 'option_1' : 'did_not_go',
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
    <div className="min-h-screen bg-surface pb-32">
      {/* Header */}
      <header className="bg-surface flex justify-between items-center w-full px-6 py-4 sticky top-0 z-50 shadow-[0_2px_8px_rgba(29,29,3,0.04)]">
        <button onClick={() => navigate(-1)} className="p-2 hover:bg-surface-container rounded-full transition-colors">
          <span className="material-symbols-outlined text-primary">arrow_back</span>
        </button>
        <h1 className="font-headline font-bold text-xl text-primary">Тур-де-Кафе</h1>
        <div className="w-10" />
      </header>

      <main className="px-6 pt-6 max-w-md mx-auto">
        {/* Hero */}
        <div className="mb-10">
          <span className="text-secondary font-semibold tracking-widest uppercase text-xs block mb-2">Ваше мнение важно</span>
          <h2 className="font-headline text-4xl font-bold text-on-background leading-tight">Как всё прошло?</h2>
          <p className="text-on-surface-variant text-lg mt-2">
            Расскажите о визите в <span className="font-semibold text-on-surface">{venueName}</span>
          </p>
        </div>

        {/* Visited? */}
        <div className="mb-8">
          <h3 className="font-headline text-xl text-on-surface mb-4">Вы посетили это место?</h3>
          <div className="bg-surface-container-low p-2 rounded-full flex gap-1">
            {[
              { key: true, label: 'Да, был(а)' },
              { key: false, label: 'Не дошёл(ла)' },
            ].map(({ key, label }) => (
              <button
                key={String(key)}
                onClick={() => setVisited(key)}
                className={`flex-1 py-3 px-4 rounded-full font-medium transition-colors text-sm ${
                  visited === key
                    ? 'bg-primary text-on-primary shadow-lg'
                    : 'text-on-surface hover:bg-surface-container'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* Rating */}
        <div className="mb-8">
          <h3 className="font-headline text-xl text-on-surface mb-4">Оцените впечатление</h3>
          <div className="flex justify-between gap-3">
            {ratingOptions.map((opt) => (
              <button
                key={opt.value}
                onClick={() => setRating(opt.value)}
                className={`flex flex-col items-center flex-1 p-4 rounded-[1rem] transition-all active:scale-95 ${
                  rating === opt.value
                    ? 'bg-primary text-on-primary shadow-lg scale-105'
                    : 'bg-surface-container-low text-on-surface-variant hover:bg-surface-container'
                }`}
              >
                <span
                  className="material-symbols-outlined text-3xl mb-1"
                  style={rating === opt.value ? { fontVariationSettings: "'FILL' 1" } : {}}
                >
                  {opt.icon}
                </span>
                <span className="text-xs font-semibold">{opt.label}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Comment */}
        <div className="mb-8">
          <h3 className="font-headline text-xl text-on-surface mb-4">Комментарий</h3>
          <textarea
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Что понравилось или нет? Что рекомендуете попробовать?"
            rows={4}
            className="w-full bg-surface-container-low rounded-[1rem] p-4 text-on-surface placeholder:text-on-surface-variant/50 resize-none outline-none focus:ring-2 focus:ring-primary/30 text-sm leading-relaxed"
          />
        </div>

        {/* Submit */}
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
