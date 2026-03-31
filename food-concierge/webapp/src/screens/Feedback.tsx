import { useState } from 'react'
import { sendDetailedFeedback, trackEvent } from '../api/client'

interface FeedbackProps {
  venueName: string
  onComplete: () => void
  onBack: () => void
}

type Overall = 'excellent' | 'ok' | 'bad'
type Fit = 'exact' | 'partial' | 'miss'
type Choice = 'option1' | 'option2' | 'other' | 'didnt_go'

const RATING_OPTIONS: {
  label: string
  sub: string
  value: Overall
  icon: string
  activeClass: string
  iconClass: string
}[] = [
  {
    label: 'Идеально',
    sub: 'Именно то, что хотел',
    value: 'excellent',
    icon: 'recommend',
    activeClass: 'border-[#9f402d] bg-[#ffdad3]/30',
    iconClass: 'text-[#795900]',
  },
  {
    label: 'Не совсем',
    sub: 'Хорошо, но не моё',
    value: 'ok',
    icon: 'sentiment_neutral',
    activeClass: 'border-[#89726d] bg-[#f2f0c4]',
    iconClass: 'text-[#56423e]',
  },
  {
    label: 'Не подошло',
    sub: 'Сегодня мимо',
    value: 'bad',
    icon: 'sentiment_very_dissatisfied',
    activeClass: 'border-[#ba1a1a] bg-[#ffdad6]/30',
    iconClass: 'text-[#ba1a1a]',
  },
]

const FIT_OPTIONS: { label: string; value: Fit }[] = [
  { label: 'Точно попала', value: 'exact' },
  { label: 'Частично', value: 'partial' },
  { label: 'Не попала', value: 'miss' },
]

const CHOICE_OPTIONS: { label: string; value: Choice }[] = [
  { label: 'Набор 1', value: 'option1' },
  { label: 'Набор 2', value: 'option2' },
  { label: 'Другое', value: 'other' },
  { label: 'Не пошёл', value: 'didnt_go' },
]

export default function Feedback({ venueName, onComplete, onBack }: FeedbackProps) {
  const [overall, setOverall] = useState<Overall | null>(null)
  const [fit, setFit] = useState<Fit | null>(null)
  const [choice, setChoice] = useState<Choice | null>(null)
  const [note, setNote] = useState('')
  const [sending, setSending] = useState(false)

  const handleSubmit = async () => {
    if (!overall) return
    setSending(true)
    try {
      await sendDetailedFeedback({
        venue_name: venueName,
        overall,
        fit: fit ?? 'partial',
        choice: choice ?? 'other',
        negative_reason: note.trim() || null,
      })
    } catch {
      // Feedback is non-critical
    }
    const ratingMap: Record<Overall, number> = { excellent: 5, ok: 3, bad: 1 }
    trackEvent('meal_feedback_submitted', {
      venue_name: venueName,
      rating: ratingMap[overall],
      has_safety_signal: overall === 'bad',
    })
    onComplete()
  }

  return (
    <div className="min-h-screen bg-[#181210]">
      {/* TopAppBar */}
      <header className="sticky top-0 z-50 flex justify-between items-center px-5 py-4 glass-nav border-b border-[#4f453c]/30">
        <button
          onClick={onBack}
          className="text-[#9b8f83] hover:text-[#e6c097] transition-colors p-2 active:scale-95"
        >
          <span className="material-symbols-outlined">arrow_back</span>
        </button>
        <h1 className="font-['Noto_Serif'] font-bold text-xl text-[#e6c097]">Ваш отзыв</h1>
        <div className="w-10" />
      </header>

      <main className="px-5 pb-32 pt-6 space-y-7">
        {/* Venue card */}
        <section className="bg-[#251e1c] rounded-xl p-4 flex items-center gap-4">
          <div className="w-10 h-10 rounded-lg bg-[#3b3331] flex items-center justify-center shrink-0">
            <span className="material-symbols-outlined text-[#e6c097] text-xl">restaurant</span>
          </div>
          <div>
            <span className="font-['Noto_Serif'] text-base font-bold text-[#ede0dc]">{venueName}</span>
            <p className="text-[#9b8f83] text-xs">Сегодня</p>
          </div>
        </section>

        {/* Q1: Overall */}
        <section>
          <h3 className="font-['Noto_Serif'] text-xl text-[#ede0dc] mb-3">Как в целом?</h3>
          <div className="grid grid-cols-1 gap-2">
            {RATING_OPTIONS.map(opt => (
              <button
                key={opt.value}
                onClick={() => setOverall(opt.value)}
                className={`flex items-center justify-between px-5 py-4 rounded-xl border transition-all active:scale-[0.98] ${
                  overall === opt.value
                    ? 'bg-[#2b1700]/60 border-[#e6c097]/60'
                    : 'bg-[#251e1c] border-[#4f453c]/50 hover:border-[#e6c097]/30'
                }`}
              >
                <div className="text-left">
                  <span className={`font-semibold text-base ${overall === opt.value ? 'text-[#e6c097]' : 'text-[#ede0dc]'}`}>
                    {opt.label}
                  </span>
                  <p className="text-xs text-[#9b8f83] mt-0.5">{opt.sub}</p>
                </div>
                <span
                  className={`material-symbols-outlined text-2xl ${
                    overall === opt.value ? 'text-[#e6c097]' : 'text-[#4f453c]'
                  }`}
                  style={overall === opt.value ? { fontVariationSettings: "'FILL' 1, 'wght' 400, 'GRAD' 0, 'opsz' 24" } : undefined}
                >
                  {opt.icon}
                </span>
              </button>
            ))}
          </div>
        </section>

        {/* Q2: Fit */}
        <section>
          <h3 className="font-['Noto_Serif'] text-xl text-[#ede0dc] mb-3">Рекомендация попала?</h3>
          <div className="flex flex-wrap gap-2">
            {FIT_OPTIONS.map(opt => (
              <button
                key={opt.value}
                onClick={() => setFit(opt.value)}
                className={`px-4 py-2 rounded-lg border text-sm font-medium transition-all active:scale-95 ${
                  fit === opt.value
                    ? 'bg-[#2b1700]/60 border-[#e6c097]/60 text-[#e6c097]'
                    : 'bg-[#251e1c] border-[#4f453c]/50 text-[#d2c4b8] hover:border-[#e6c097]/30'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </section>

        {/* Q3: Choice */}
        <section>
          <h3 className="font-['Noto_Serif'] text-xl text-[#ede0dc] mb-3">Что выбрали?</h3>
          <div className="flex flex-wrap gap-2">
            {CHOICE_OPTIONS.map(opt => (
              <button
                key={opt.value}
                onClick={() => setChoice(opt.value)}
                className={`px-4 py-2 rounded-lg border text-sm font-medium transition-all active:scale-95 flex items-center gap-1.5 ${
                  choice === opt.value
                    ? 'bg-[#2b1700]/60 border-[#e6c097]/60 text-[#e6c097]'
                    : 'bg-[#251e1c] border-[#4f453c]/50 text-[#d2c4b8] hover:border-[#e6c097]/30'
                }`}
              >
                {choice === opt.value && (
                  <span className="material-symbols-outlined text-sm ms-fill">check</span>
                )}
                {opt.label}
              </button>
            ))}
          </div>
        </section>

        {/* Optional note */}
        <section>
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-['Noto_Serif'] text-xl text-[#ede0dc]">Что можно улучшить?</h3>
            <span className="text-[10px] uppercase tracking-widest text-[#9b8f83] font-semibold">Опционально</span>
          </div>
          <textarea
            value={note}
            onChange={e => setNote(e.target.value)}
            placeholder="Расскажите об атмосфере, вкусе или сервисе..."
            rows={4}
            className="w-full bg-[#251e1c] rounded-xl p-4 border border-[#4f453c]/50 outline-none text-[#ede0dc] placeholder:text-[#9b8f83] focus:border-[#e6c097]/40 transition-colors resize-none"
          />
        </section>
      </main>

      {/* Footer actions */}
      <footer className="fixed bottom-0 left-0 w-full px-5 pt-4 pb-32 bg-gradient-to-t from-[#181210] via-[#181210]/95 to-transparent flex flex-col gap-3">
        <button
          onClick={handleSubmit}
          disabled={!overall || sending}
          className="w-full py-4 bg-[#e6c097] text-[#432b0e] rounded-xl font-bold text-lg shadow-[0_8px_32px_rgba(230,192,151,0.15)] active:scale-[0.97] transition-all disabled:opacity-50"
        >
          {sending ? 'Отправляю...' : 'Отправить'}
        </button>
        <button
          onClick={onComplete}
          className="w-full py-2 text-[#9b8f83] font-medium text-sm hover:text-[#d2c4b8] transition-colors"
        >
          Пропустить
        </button>
      </footer>
    </div>
  )
}
