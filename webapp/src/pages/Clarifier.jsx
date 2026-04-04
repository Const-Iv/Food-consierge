import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Icon from '../components/Icon'
import BottomNav from '../components/BottomNav'

const timeOptions = [
  { key: 'fast', icon: 'timer', label: 'Быстро', sub: '30–45 мин' },
  { key: 'normal', icon: 'restaurant', label: 'Обычный обед', sub: '~ 1–1.5 часа' },
  { key: 'long', icon: 'wine_bar', label: 'Долго', sub: '2+ часа' },
]

const companyOptions = ['Один', 'Деловая встреча', 'С друзьями', 'Семья']

const budgetLevels = [
  { label: 'Эконом', value: 700, symbol: '$' },
  { label: 'Средний', value: 1500, symbol: '$$' },
  { label: 'Выше среднего', value: 3000, symbol: '$$$' },
  { label: 'Премиум', value: null, symbol: '$$$$' },
]

export default function Clarifier() {
  const navigate = useNavigate()
  const [time, setTime] = useState('normal')
  const [company, setCompany] = useState('Деловая встреча')
  const [budgetIdx, setBudgetIdx] = useState(1)

  const savedLocation = JSON.parse(localStorage.getItem('fc_location') || 'null')
  const lat = savedLocation?.lat || 58.6035
  const lon = savedLocation?.lon || 49.6668

  const selectedBudget = budgetLevels[budgetIdx]

  return (
    <div className="min-h-screen bg-surface pb-36">
      {/* Ambient background */}
      <div className="fixed inset-0 pointer-events-none -z-10" style={{
        background: 'radial-gradient(circle at 70% 20%, #ffdfa0 0%, transparent 50%), radial-gradient(circle at 10% 80%, #e2725b 0%, transparent 40%)',
        opacity: 0.15,
      }} />

      {/* Header */}
      <header className="fixed top-0 w-full z-50 flex justify-between items-center px-6 h-16 bg-surface/90 backdrop-blur-sm">
        <div className="flex items-center gap-4">
          <button
            onClick={() => navigate(-1)}
            className="p-2 hover:bg-surface-container transition-colors rounded-full"
          >
            <span className="material-symbols-outlined text-on-surface">arrow_back</span>
          </button>
          <h1 className="font-headline font-bold text-xl text-primary">Тур-де-Кафе</h1>
        </div>
      </header>

      <main className="pt-24 pb-32 px-6 max-w-2xl mx-auto">
        {/* Hero */}
        <div className="mb-12">
          <span className="text-secondary font-semibold tracking-widest uppercase text-xs block mb-2">Консьерж-сервис</span>
          <h2 className="font-headline text-5xl font-bold text-on-background leading-tight mb-4">
            Лучший выбор <span className="text-primary italic">прямо сейчас.</span>
          </h2>
          <p className="text-on-surface-variant text-lg max-w-md">
            Настройте пожелания, и мы подберём идеальный гастрономический маршрут.
          </p>
        </div>

        <div className="space-y-10">
          {/* Time */}
          <div className="space-y-4">
            <label className="font-headline text-2xl text-on-background block">Сколько есть времени?</label>
            <div className="grid grid-cols-3 gap-3">
              {timeOptions.map((opt) => (
                <button
                  key={opt.key}
                  onClick={() => setTime(opt.key)}
                  className={`flex flex-col items-center justify-center p-6 rounded-[1rem] transition-all text-center group active:scale-95 duration-200 ${
                    time === opt.key
                      ? 'bg-surface-container-highest border-2 border-primary'
                      : 'bg-surface-container-low border border-transparent hover:border-primary/30'
                  }`}
                >
                  <span className="material-symbols-outlined text-primary mb-2 text-3xl" style={time === opt.key ? { fontVariationSettings: "'FILL' 1" } : {}}>
                    {opt.icon}
                  </span>
                  <span className="font-medium text-on-surface text-sm">{opt.label}</span>
                  <span className="text-xs text-on-surface-variant mt-1">{opt.sub}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Company */}
          <div className="space-y-4">
            <label className="font-headline text-2xl text-on-background block">С кем вы?</label>
            <div className="bg-surface-container-low p-2 rounded-full flex gap-1 flex-wrap">
              {companyOptions.map((opt) => (
                <button
                  key={opt}
                  onClick={() => setCompany(opt)}
                  className={`flex-1 py-3 px-4 rounded-full text-sm font-medium transition-colors whitespace-nowrap ${
                    company === opt
                      ? 'bg-primary text-on-primary shadow-lg'
                      : 'text-on-surface hover:bg-surface-container'
                  }`}
                >
                  {opt}
                </button>
              ))}
            </div>
          </div>

          {/* Budget */}
          <div className="space-y-4">
            <div className="flex justify-between items-end">
              <label className="font-headline text-2xl text-on-background block">Бюджет</label>
              <span className="text-secondary font-bold text-xl">{selectedBudget.symbol}</span>
            </div>
            <div className="px-2 py-6">
              <div className="relative h-2 bg-surface-container-highest rounded-full">
                <div
                  className="absolute h-full bg-primary rounded-full transition-all"
                  style={{ width: `${((budgetIdx + 1) / budgetLevels.length) * 100}%` }}
                />
                <input
                  type="range"
                  min={0}
                  max={budgetLevels.length - 1}
                  value={budgetIdx}
                  onChange={(e) => setBudgetIdx(Number(e.target.value))}
                  className="absolute inset-0 w-full opacity-0 cursor-pointer h-full"
                />
                <div
                  className="absolute w-8 h-8 bg-white border-4 border-primary rounded-full top-1/2 -translate-y-1/2 -translate-x-1/2 shadow-xl pointer-events-none transition-all"
                  style={{ left: `${((budgetIdx + 1) / budgetLevels.length) * 100}%` }}
                />
              </div>
              <div className="flex justify-between mt-4 text-xs font-bold text-on-surface-variant tracking-widest uppercase">
                {budgetLevels.map((b) => (
                  <span key={b.label}>{b.label}</span>
                ))}
              </div>
            </div>
          </div>

          {/* Info bento */}
          <div className="grid grid-cols-2 gap-4">
            <div className="bg-surface-container-low p-6 rounded-[1rem] flex flex-col justify-between">
              <span className="material-symbols-outlined text-secondary">verified_user</span>
              <div>
                <h4 className="font-bold text-on-surface mt-4">Диетический профиль</h4>
                <p className="text-sm text-on-surface-variant">Предпочтения применены</p>
              </div>
            </div>
            <div className="bg-surface-container-low p-6 rounded-[1rem] flex flex-col justify-between">
              <span className="material-symbols-outlined text-secondary">location_on</span>
              <div>
                <h4 className="font-bold text-on-surface mt-4">Локация</h4>
                <p className="text-sm text-on-surface-variant">В радиусе 5 км от вас</p>
              </div>
            </div>
          </div>
        </div>
      </main>

      {/* Floating CTA */}
      <div className="fixed bottom-24 left-0 right-0 px-6 z-40 max-w-2xl mx-auto">
        <button
          onClick={() => navigate('/results', {
            state: {
              query: `${company.toLowerCase()} ${time}`,
              budgetMax: selectedBudget.value,
              lat,
              lon,
            },
          })}
          className="w-full bg-gradient-to-r from-primary to-primary-container text-on-primary py-5 rounded-[1.5rem] font-bold text-lg shadow-[0_8px_32px_rgba(159,64,45,0.3)] active:scale-95 transition-transform flex items-center justify-center gap-3"
        >
          <span>Найти варианты</span>
          <span className="material-symbols-outlined">arrow_forward</span>
        </button>
      </div>

      <BottomNav />
    </div>
  )
}
