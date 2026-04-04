import { useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'

const timeOptions = [
  { key: '45min', icon: 'timer', label: '45 мин', sub: 'Быстрый перекус' },
  { key: '60min', icon: 'restaurant', label: '60+ мин', sub: 'Спокойный обед' },
]

export default function TimeSelection() {
  const navigate = useNavigate()
  const location = useLocation()
  const quickFlow = location.state?.quickFlow
  const [selected, setSelected] = useState(null)

  const handleContinue = () => {
    if (!selected) return
    localStorage.setItem('fc_time_preference', selected)

    if (quickFlow) {
      const queryText = localStorage.getItem('fc_pending_query') || 'посоветуй что поесть'
      let lat = 58.6035, lon = 49.6668
      try {
        const loc = JSON.parse(localStorage.getItem('fc_location'))
        if (loc?.lat && loc?.lon) { lat = loc.lat; lon = loc.lon }
      } catch {}
      navigate('/results', { state: { query: queryText, lat, lon } })
    } else {
      navigate('/onboarding/save')
    }
  }

  return (
    <div className="min-h-screen bg-surface flex flex-col">
      {/* Ambient background */}
      <div className="fixed inset-0 pointer-events-none -z-10" style={{
        background: 'radial-gradient(circle at 70% 20%, #ffdfa0 0%, transparent 50%), radial-gradient(circle at 10% 80%, #e2725b 0%, transparent 40%)',
        opacity: 0.15,
      }} />

      {/* Header */}
      <header className="fixed top-0 w-full z-50 flex items-center px-6 h-16 bg-surface/90 backdrop-blur-sm">
        <button
          onClick={() => navigate(-1)}
          className="p-2 hover:bg-surface-container transition-colors rounded-full"
        >
          <span className="material-symbols-outlined text-on-surface">arrow_back</span>
        </button>
        <h1 className="font-headline font-bold text-xl text-primary flex-1 text-center pr-10">Тур-де-Кафе</h1>
      </header>

      {/* Content */}
      <main className="flex-1 pt-24 px-6 max-w-2xl mx-auto w-full flex flex-col items-center">
        <div className="mb-10 text-center">
          <h2 className="font-headline text-4xl font-bold text-on-background leading-tight mb-3">
            Сколько у вас времени?
          </h2>
          <p className="text-on-surface-variant text-lg max-w-sm mx-auto">
            Мы подберём места, где вы точно успеете поесть
          </p>
        </div>

        <div className="w-full space-y-4">
          {timeOptions.map((opt) => (
            <button
              key={opt.key}
              onClick={() => setSelected(opt.key)}
              className={`w-full flex items-center gap-5 p-6 rounded-[1rem] transition-all active:scale-[0.98] duration-200 ${
                selected === opt.key
                  ? 'bg-surface-container-highest border-2 border-primary'
                  : 'bg-surface-container-low border border-transparent hover:border-primary/30'
              }`}
            >
              <span
                className="material-symbols-outlined text-primary text-4xl"
                style={selected === opt.key ? { fontVariationSettings: "'FILL' 1" } : {}}
              >
                {opt.icon}
              </span>
              <div className="text-left">
                <span className="font-bold text-on-surface text-xl block">{opt.label}</span>
                <span className="text-sm text-on-surface-variant">{opt.sub}</span>
              </div>
            </button>
          ))}
        </div>
      </main>

      {/* Fixed bottom CTA */}
      <div className="fixed bottom-0 left-0 right-0 px-6 pb-8 pt-4 z-40 max-w-2xl mx-auto bg-gradient-to-t from-surface via-surface to-transparent">
        <button
          onClick={handleContinue}
          disabled={!selected}
          className={`w-full py-5 rounded-[1.5rem] font-bold text-lg shadow-[0_8px_32px_rgba(159,64,45,0.3)] active:scale-95 transition-all flex items-center justify-center gap-3 ${
            selected
              ? 'bg-gradient-to-r from-primary to-primary-container text-on-primary'
              : 'bg-surface-container-highest text-on-surface-variant opacity-60 cursor-not-allowed shadow-none'
          }`}
        >
          <span>Показать варианты</span>
          <span className="material-symbols-outlined">arrow_forward</span>
        </button>
      </div>
    </div>
  )
}
