import { useState } from 'react'
import { sendDetailedFeedback } from '../api/client'

interface FeedbackProps {
  venueName: string
  onComplete: () => void
  onBack: () => void
}

type Overall = 'excellent' | 'ok' | 'bad'
type Fit = 'exact' | 'partial' | 'miss'
type Choice = 'option1' | 'option2' | 'other' | 'didnt_go'
type NegativeReason = 'expensive' | 'slow' | 'restrictions' | 'place' | 'other'

const OVERALL_OPTIONS: { label: string; value: Overall }[] = [
  { label: 'Отлично', value: 'excellent' },
  { label: 'Нормально', value: 'ok' },
  { label: 'Не подошло', value: 'bad' },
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

const NEGATIVE_OPTIONS: { label: string; value: NegativeReason }[] = [
  { label: 'Дорого', value: 'expensive' },
  { label: 'Долго', value: 'slow' },
  { label: 'Не подошло по ограничениям', value: 'restrictions' },
  { label: 'Не понравилось место', value: 'place' },
  { label: 'Другое', value: 'other' },
]

export default function Feedback({ venueName, onComplete, onBack }: FeedbackProps) {
  const [step, setStep] = useState(0)
  const [overall, setOverall] = useState<Overall | null>(null)
  const [fit, setFit] = useState<Fit | null>(null)
  const [choice, setChoice] = useState<Choice | null>(null)
  const [sending, setSending] = useState(false)

  const isNegative = overall === 'bad' || fit === 'miss'

  const handleOverall = (val: Overall) => {
    setOverall(val)
    setStep(1)
  }

  const handleFit = (val: Fit) => {
    setFit(val)
    setStep(2)
  }

  const handleChoice = (val: Choice) => {
    setChoice(val)
    const needsFollowUp = overall === 'bad' || fit === 'miss'
    if (needsFollowUp) {
      setStep(3) // negative follow-up
    } else {
      submitFeedback(val, null)
    }
  }

  const handleNegativeReason = (reason: NegativeReason) => {
    submitFeedback(choice!, reason)
  }

  const submitFeedback = async (ch: Choice, negativeReason: NegativeReason | null) => {
    setSending(true)
    try {
      await sendDetailedFeedback({
        venue_name: venueName,
        overall: overall!,
        fit: fit!,
        choice: ch,
        negative_reason: negativeReason,
      })
    } catch {
      // Silently fail — feedback is non-critical
    }
    onComplete()
  }

  const titles = [
    'Как в целом?',
    'Насколько попало в запрос?',
    'Что выбрали?',
    'Что не подошло?',
  ]

  const stepCount = isNegative ? 4 : 3

  return (
    <div className="p-4 min-h-screen flex flex-col">
      <button onClick={onBack} className="text-[var(--terracotta)] mb-4 self-start">
        &larr; Назад
      </button>

      {/* Progress dots */}
      <div className="flex gap-2 justify-center mb-6">
        {Array.from({ length: stepCount }).map((_, i) => (
          <div
            key={i}
            className={`w-2.5 h-2.5 rounded-full transition-colors ${
              i <= step ? 'bg-[var(--terracotta)]' : 'bg-gray-300'
            }`}
          />
        ))}
      </div>

      <p className="text-sm text-gray-500 text-center mb-2">{venueName}</p>
      <h2 className="text-xl font-bold text-center mb-8">{titles[step]}</h2>

      <div className="flex flex-col gap-3 max-w-sm mx-auto w-full">
        {step === 0 &&
          OVERALL_OPTIONS.map((opt) => (
            <ChipButton key={opt.value} label={opt.label} onClick={() => handleOverall(opt.value)} />
          ))}

        {step === 1 &&
          FIT_OPTIONS.map((opt) => (
            <ChipButton key={opt.value} label={opt.label} onClick={() => handleFit(opt.value)} />
          ))}

        {step === 2 &&
          CHOICE_OPTIONS.map((opt) => (
            <ChipButton key={opt.value} label={opt.label} onClick={() => handleChoice(opt.value)} />
          ))}

        {step === 3 &&
          NEGATIVE_OPTIONS.map((opt) => (
            <ChipButton key={opt.value} label={opt.label} onClick={() => handleNegativeReason(opt.value)} />
          ))}
      </div>

      {sending && (
        <p className="text-center text-gray-500 mt-6">Отправляю...</p>
      )}
    </div>
  )
}

function ChipButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="px-4 py-3 rounded-xl border-2 border-[var(--terracotta)] text-[var(--terracotta)] font-medium
                 hover:bg-[var(--terracotta)] hover:text-white active:bg-[var(--terracotta)] active:text-white
                 transition-colors text-center"
    >
      {label}
    </button>
  )
}
