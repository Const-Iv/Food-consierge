import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Chip from '../components/Chip'
import Icon from '../components/Icon'
import { clarifierOptions } from '../data/mock'

const questions = [
  { key: 'time', label: 'Сколько времени?', default: '30 мин' },
  { key: 'budget', label: 'Бюджет', default: 'до 1000₽' },
  { key: 'format', label: 'Формат', default: 'На месте' },
  { key: 'scenario', label: 'Сценарий', default: 'Быстро' },
]

export default function Clarifier() {
  const navigate = useNavigate()
  const [answers, setAnswers] = useState(
    Object.fromEntries(questions.map((q) => [q.key, q.default]))
  )

  return (
    <div className="min-h-screen flex flex-col bg-surface">
      {/* Header */}
      <header className="flex items-center px-6 py-4 bg-surface/80 backdrop-blur-md sticky top-0 z-50">
        <button
          onClick={() => navigate(-1)}
          className="mr-4 p-2 -ml-2 hover:bg-surface-high rounded-full transition-colors"
        >
          <Icon name="arrow_back" className="text-primary" />
        </button>
        <h1 className="font-headline font-bold text-xl tracking-tight text-primary">
          Уточним запрос
        </h1>
      </header>

      <main className="flex-1 px-6 pt-8 pb-32 space-y-10">
        {/* Intro */}
        <section className="space-y-2">
          <p className="text-secondary font-medium tracking-wide text-xs uppercase opacity-80">
            Персонализация
          </p>
          <h2 className="font-headline text-3xl leading-tight">
            Выберите то, что подходит вам сейчас
          </h2>
        </section>

        {/* Question blocks */}
        {questions.map(({ key, label }) => (
          <section key={key} className="space-y-4">
            <h3 className="font-headline text-xl">{label}</h3>
            <div className="flex flex-wrap gap-2">
              {clarifierOptions[key].map((option) => (
                <Chip
                  key={option}
                  label={option}
                  selected={answers[key] === option}
                  onClick={() => setAnswers((prev) => ({ ...prev, [key]: option }))}
                />
              ))}
            </div>
          </section>
        ))}
      </main>

      {/* CTA */}
      <footer className="fixed bottom-0 left-0 right-0 max-w-md mx-auto p-6 bg-gradient-to-t from-surface via-surface/95 to-transparent">
        <button
          onClick={() => {
            const budgetMap = { 'до 700₽': 700, 'до 1000₽': 1000, 'до 1500₽': 1500, 'без лимита': null }
            const formatMap = { 'На месте': 'dine_in', 'С собой': 'takeaway', 'Доставка': 'delivery' }
            navigate('/results', {
              state: {
                query: `${answers.scenario} ${answers.format}`.toLowerCase(),
                budgetMax: budgetMap[answers.budget],
                format: formatMap[answers.format],
                lat: 58.6035,
                lon: 49.6668,
              },
            })
          }}
          className="w-full bg-primary text-on-primary py-5 rounded-2xl text-lg font-semibold shadow-ambient hover:brightness-110 active:scale-[0.98] transition-all flex items-center justify-center gap-2"
        >
          Найти варианты
          <Icon name="arrow_right_alt" className="text-xl" />
        </button>
      </footer>
    </div>
  )
}
