import { useState } from 'react'

interface ClarifierProps {
  initialQuery?: string
  onComplete: (query: string) => void
  onBack: () => void
}

type TimeOption = '15 мин' | '30 мин' | '45+ мин' | null
type FormatOption = 'на месте' | 'с собой' | 'доставка' | null
type ScenarioOption = 'быстро' | 'встреча' | 'спокойно поесть' | 'после тренировки' | null

const TIME_OPTIONS: { label: string; sub: string; icon: string; value: TimeOption }[] = [
  { label: 'Быстро', sub: '15–30 мин', icon: 'timer', value: '15 мин' },
  { label: 'Обычно', sub: '~45 мин', icon: 'restaurant', value: '30 мин' },
  { label: 'Не спеша', sub: '1+ час', icon: 'wine_bar', value: '45+ мин' },
]

const BUDGET_OPTIONS = ['до 700₽', 'до 1000₽', 'до 1500₽', 'без лимита'] as const
const FORMAT_OPTIONS: { label: string; icon: string; value: FormatOption }[] = [
  { label: 'На месте', icon: 'chair_alt', value: 'на месте' },
  { label: 'С собой', icon: 'takeout_dining', value: 'с собой' },
  { label: 'Доставка', icon: 'delivery_dining', value: 'доставка' },
]
const SCENARIO_OPTIONS: { label: string; value: ScenarioOption }[] = [
  { label: 'Быстро перекусить', value: 'быстро' },
  { label: 'Деловая встреча', value: 'встреча' },
  { label: 'Спокойно поесть', value: 'спокойно поесть' },
  { label: 'После тренировки', value: 'после тренировки' },
]

export default function Clarifier({ initialQuery = '', onComplete, onBack }: ClarifierProps) {
  const [time, setTime] = useState<TimeOption>(null)
  const [budget, setBudget] = useState<string | null>(null)
  const [format, setFormat] = useState<FormatOption>(null)
  const [scenario, setScenario] = useState<ScenarioOption>(null)

  const handleFind = () => {
    const parts: string[] = []
    if (initialQuery) parts.push(initialQuery)
    if (scenario) parts.push(scenario)
    if (time) parts.push(time)
    if (budget) parts.push(budget)
    if (format) parts.push(format)
    const query = parts.filter(Boolean).join(', ') || 'посоветуй что поесть'
    onComplete(query)
  }

  return (
    <div className="min-h-screen bg-[#0e0e0e]">
      {/* TopAppBar */}
      <header className="sticky top-0 z-50 flex items-center px-5 py-4 bg-neutral-900/70 backdrop-blur-xl border-b border-white/5">
        <button
          onClick={onBack}
          className="mr-4 p-2 -ml-2 text-[#ababab] hover:text-[#cefc20] transition-colors"
        >
          <span className="material-symbols-outlined">arrow_back</span>
        </button>
        <h1 className="font-['Manrope'] font-bold text-xl text-[#cefc20]">Уточним запрос</h1>
      </header>

      <main className="px-5 pb-32 pt-6 space-y-8">
        {/* Hero */}
        <section>
          <p className="text-[10px] uppercase tracking-widest text-[#cefc20] mb-2">Персонализация</p>
          <h2 className="font-['Manrope'] text-3xl text-white leading-tight">
            Лучший выбор<br /><span className="italic text-[#cefc20]">прямо сейчас.</span>
          </h2>
        </section>

        {/* Time */}
        <section>
          <h3 className="font-['Manrope'] text-lg text-white mb-3">Сколько есть времени?</h3>
          <div className="grid grid-cols-3 gap-3">
            {TIME_OPTIONS.map(opt => (
              <button
                key={opt.value}
                onClick={() => setTime(time === opt.value ? null : opt.value)}
                className={`flex flex-col items-center justify-center p-4 rounded-full border transition-all duration-200 active:scale-95 ${
                  time === opt.value
                    ? 'bg-[#cefc20]/10 border-[#cefc20]/60 text-[#cefc20]'
                    : 'bg-[#262626] border-[#262626] text-white hover:border-[#cefc20]/20'
                }`}
              >
                <span className="material-symbols-outlined text-2xl mb-1">{opt.icon}</span>
                <span className="font-medium text-sm">{opt.label}</span>
                <span className="text-xs opacity-60 mt-0.5">{opt.sub}</span>
              </button>
            ))}
          </div>
        </section>

        {/* Budget */}
        <section>
          <h3 className="font-['Manrope'] text-lg text-white mb-3">Бюджет</h3>
          <div className="flex flex-wrap gap-2">
            {BUDGET_OPTIONS.map(opt => (
              <button
                key={opt}
                onClick={() => setBudget(budget === opt ? null : opt)}
                className={`px-4 py-2.5 rounded-full border text-sm font-medium transition-all active:scale-95 ${
                  budget === opt
                    ? 'bg-[#cefc20]/10 border-[#cefc20]/60 text-[#cefc20]'
                    : 'bg-[#262626] border-[#262626] text-white hover:border-[#cefc20]/20'
                }`}
              >
                {opt}
              </button>
            ))}
          </div>
        </section>

        {/* Format */}
        <section>
          <h3 className="font-['Manrope'] text-lg text-white mb-3">Формат</h3>
          <div className="bg-[#262626] p-1 rounded-full flex gap-1">
            {FORMAT_OPTIONS.map(opt => (
              <button
                key={opt.value}
                onClick={() => setFormat(format === opt.value ? null : opt.value)}
                className={`flex-1 py-2.5 px-2 rounded-full text-sm font-medium transition-all duration-200 flex items-center justify-center gap-1.5 ${
                  format === opt.value
                    ? 'bg-[#cefc20] text-[#506500]'
                    : 'text-[#ababab] hover:text-white'
                }`}
              >
                <span className="material-symbols-outlined text-base">{opt.icon}</span>
                {opt.label}
              </button>
            ))}
          </div>
        </section>

        {/* Scenario */}
        <section>
          <h3 className="font-['Manrope'] text-lg text-white mb-3">Сценарий</h3>
          <div className="flex flex-wrap gap-2">
            {SCENARIO_OPTIONS.map(opt => (
              <button
                key={opt.value}
                onClick={() => setScenario(scenario === opt.value ? null : opt.value)}
                className={`px-4 py-2.5 rounded-full border text-sm font-medium transition-all active:scale-95 ${
                  scenario === opt.value
                    ? 'bg-[#cefc20]/10 border-[#cefc20]/60 text-[#cefc20]'
                    : 'bg-[#262626] border-[#262626] text-white hover:border-[#cefc20]/20'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </section>
      </main>

      {/* Fixed CTA */}
      <footer className="fixed bottom-0 left-0 right-0 px-5 pb-32 pt-4 bg-gradient-to-t from-[#0e0e0e] via-[#0e0e0e]/95 to-transparent pointer-events-none">
        <button
          onClick={handleFind}
          className="w-full pointer-events-auto py-5 rounded-full bg-[#cefc20] text-[#506500] font-bold text-lg shadow-[0_8px_32px_rgba(206,252,32,0.15)] active:scale-[0.98] transition-all duration-200 flex items-center justify-center gap-3"
        >
          <span>Найти варианты</span>
          <span className="material-symbols-outlined">arrow_forward</span>
        </button>
      </footer>
    </div>
  )
}
