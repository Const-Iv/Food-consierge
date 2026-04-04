import { useState } from 'react'
import { submitVisitSurvey } from '../api/client'

const TAGS = ['Кухня', 'Атмосфера', 'Цена', 'Сервис']

interface SurveyIntent {
  venueId: number
  venueName: string
  timestamp: number
}

interface Props {
  intent: SurveyIntent
  onClose: () => void
}

export default function SurveyModal({ intent, onClose }: Props) {
  const [step, setStep] = useState<'ask' | 'rate' | 'done'>('ask')
  const [rating, setRating] = useState(0)
  const [hoverRating, setHoverRating] = useState(0)
  const [tags, setTags] = useState<Set<string>>(new Set())
  const [willReturn, setWillReturn] = useState<boolean | null>(null)
  const [comment, setComment] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const toggleTag = (t: string) => {
    setTags(prev => {
      const next = new Set(prev)
      next.has(t) ? next.delete(t) : next.add(t)
      return next
    })
  }

  const handleNotVisited = async () => {
    await submitVisitSurvey({
      venue_id: intent.venueId,
      venue_name: intent.venueName,
      visited: false,
    }).catch(() => {})
    onClose()
  }

  const handleSubmit = async () => {
    setSubmitting(true)
    await submitVisitSurvey({
      venue_id: intent.venueId,
      venue_name: intent.venueName,
      visited: true,
      rating,
      will_return: willReturn,
      comment: comment.trim() || undefined,
    }).catch(() => {})
    setStep('done')
    setSubmitting(false)
    setTimeout(onClose, 1800)
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md bg-[#1a1a1a] rounded-t-[2rem] px-6 pt-6 pb-10 shadow-2xl"
        onClick={e => e.stopPropagation()}
      >
        {/* Handle */}
        <div className="w-10 h-1 bg-[#262626] rounded-full mx-auto mb-6" />

        {step === 'ask' && (
          <>
            <p className="text-[#ababab] text-sm mb-1">Вы строили маршрут в</p>
            <h2 className="font-['Manrope'] text-2xl font-bold text-white mb-6">{intent.venueName}</h2>
            <p className="text-white font-semibold mb-5">Удалось побывать?</p>
            <div className="space-y-3">
              <button
                onClick={() => setStep('rate')}
                className="w-full py-4 bg-[#cefc20] text-[#506500] font-bold rounded-full active:scale-95 transition-transform"
              >
                Да, был там!
              </button>
              <button
                onClick={handleNotVisited}
                className="w-full py-4 bg-[#262626] text-white font-semibold rounded-full active:scale-95 transition-transform"
              >
                Нет, не получилось
              </button>
            </div>
          </>
        )}

        {step === 'rate' && (
          <>
            <h2 className="font-['Manrope'] text-2xl font-bold text-white mb-1">Как вам?</h2>
            <p className="text-[#ababab] text-sm mb-5">{intent.venueName}</p>

            {/* Stars */}
            <div className="flex gap-2 mb-6">
              {[1, 2, 3, 4, 5].map(n => (
                <button
                  key={n}
                  onClick={() => setRating(n)}
                  onMouseEnter={() => setHoverRating(n)}
                  onMouseLeave={() => setHoverRating(0)}
                  className="text-4xl transition-transform active:scale-90"
                >
                  <span className={(hoverRating || rating) >= n ? 'text-yellow-400' : 'text-[#262626]'}>
                    ★
                  </span>
                </button>
              ))}
            </div>

            {/* Tags */}
            <p className="text-white text-sm font-semibold mb-3">Что понравилось?</p>
            <div className="flex flex-wrap gap-2 mb-5">
              {TAGS.map(t => (
                <button
                  key={t}
                  onClick={() => toggleTag(t)}
                  className={`px-4 py-2 rounded-full text-sm font-medium border transition-colors ${
                    tags.has(t)
                      ? 'bg-[#cefc20] text-[#506500] border-[#cefc20]'
                      : 'bg-[#262626] text-[#ababab] border-[#262626]'
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>

            {/* Will return */}
            <p className="text-white text-sm font-semibold mb-3">Вернёшься?</p>
            <div className="flex gap-3 mb-5">
              {[true, false].map(v => (
                <button
                  key={String(v)}
                  onClick={() => setWillReturn(v)}
                  className={`flex-1 py-2 rounded-full text-sm font-semibold border transition-colors ${
                    willReturn === v
                      ? 'bg-[#cefc20]/20 text-[#cefc20] border-[#cefc20]/40'
                      : 'bg-[#262626] text-[#ababab] border-[#262626]'
                  }`}
                >
                  {v ? 'Да' : 'Нет'}
                </button>
              ))}
            </div>

            {/* Comment */}
            <textarea
              value={comment}
              onChange={e => setComment(e.target.value)}
              placeholder="Комментарий (необязательно)"
              maxLength={300}
              rows={2}
              className="w-full bg-[#262626] rounded-xl px-4 py-3 text-sm text-white placeholder:text-[#ababab] resize-none mb-5 outline-none border border-[#262626] focus:border-[#cefc20]/30 transition-colors"
            />

            <button
              onClick={handleSubmit}
              disabled={!rating || submitting}
              className="w-full py-4 bg-[#cefc20] text-[#506500] font-bold rounded-full disabled:opacity-40 active:scale-95 transition-transform"
            >
              {submitting ? 'Отправляем...' : 'Готово'}
            </button>
          </>
        )}

        {step === 'done' && (
          <div className="text-center py-6">
            <span className="text-5xl block mb-4">🙌</span>
            <h2 className="font-['Manrope'] text-2xl font-bold text-white mb-2">Спасибо!</h2>
            <p className="text-[#ababab] text-sm">Ваш отзыв поможет нам улучшать рекомендации</p>
          </div>
        )}
      </div>
    </div>
  )
}
