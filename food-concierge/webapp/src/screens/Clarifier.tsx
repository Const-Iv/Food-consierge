import { useState } from 'react'

interface ClarifierProps {
  onComplete: (query: string) => void
  onBack: () => void
}

interface Step {
  title: string
  options: { label: string; value: string }[]
}

const STEPS: Step[] = [
  {
    title: 'Сколько времени есть?',
    options: [
      { label: '15 мин', value: '15 мин' },
      { label: '30 мин', value: '30 мин' },
      { label: '45+ мин', value: '45+ мин' },
      { label: 'Не важно', value: '' },
    ],
  },
  {
    title: 'Бюджет на человека?',
    options: [
      { label: 'До 700₽', value: 'до 700₽' },
      { label: 'До 1000₽', value: 'до 1000₽' },
      { label: 'До 1500₽', value: 'до 1500₽' },
      { label: 'Без лимита', value: '' },
    ],
  },
  {
    title: 'Формат?',
    options: [
      { label: 'На месте', value: 'на месте' },
      { label: 'С собой', value: 'с собой' },
      { label: 'Доставка', value: 'доставка' },
    ],
  },
  {
    title: 'Сценарий?',
    options: [
      { label: 'Быстро перекусить', value: 'быстро' },
      { label: 'Встреча', value: 'встреча' },
      { label: 'Спокойно поесть', value: 'спокойно поесть' },
      { label: 'После тренировки', value: 'после тренировки' },
      { label: 'Безопасный выбор', value: 'безопасный' },
    ],
  },
]

export default function Clarifier({ onComplete, onBack }: ClarifierProps) {
  const [stepIndex, setStepIndex] = useState(0)
  const [answers, setAnswers] = useState<string[]>([])

  const step = STEPS[stepIndex]

  const handleSelect = (value: string) => {
    const next = [...answers, value]

    if (stepIndex < STEPS.length - 1) {
      setAnswers(next)
      setStepIndex(stepIndex + 1)
    } else {
      // Build query from non-empty answers
      const query = next.filter(Boolean).join(', ') || 'посоветуй что поесть'
      onComplete(query)
    }
  }

  const handleBack = () => {
    if (stepIndex === 0) {
      onBack()
    } else {
      setAnswers(answers.slice(0, -1))
      setStepIndex(stepIndex - 1)
    }
  }

  return (
    <div className="p-4 min-h-screen flex flex-col">
      {/* Back */}
      <button onClick={handleBack} className="text-[var(--terracotta)] mb-4 self-start">
        &larr; Назад
      </button>

      {/* Progress dots */}
      <div className="flex gap-2 justify-center mb-8">
        {STEPS.map((_, i) => (
          <div
            key={i}
            className={`w-2.5 h-2.5 rounded-full transition-colors ${
              i <= stepIndex ? 'bg-[var(--terracotta)]' : 'bg-gray-300'
            }`}
          />
        ))}
      </div>

      {/* Step title */}
      <h2 className="text-xl font-bold text-center mb-8">{step.title}</h2>

      {/* Chips */}
      <div className="flex flex-col gap-3 max-w-sm mx-auto w-full">
        {step.options.map((opt) => (
          <button
            key={opt.label}
            onClick={() => handleSelect(opt.value)}
            className="px-4 py-3 rounded-xl border-2 border-[var(--terracotta)] text-[var(--terracotta)] font-medium
                       hover:bg-[var(--terracotta)] hover:text-white active:bg-[var(--terracotta)] active:text-white
                       transition-colors text-center"
          >
            {opt.label}
          </button>
        ))}
      </div>
    </div>
  )
}
