import { useNavigate } from 'react-router-dom'
import { useState } from 'react'
import BottomNav from '../components/BottomNav'
import Chip from '../components/Chip'
import Icon from '../components/Icon'
import { quickScenarios } from '../data/mock'

export default function Home() {
  const navigate = useNavigate()
  const [selected, setSelected] = useState(new Set())

  const toggle = (label) => {
    setSelected((prev) => {
      const next = new Set(prev)
      next.has(label) ? next.delete(label) : next.add(label)
      return next
    })
  }

  return (
    <div className="min-h-screen flex flex-col">
      {/* Header */}
      <header className="bg-surface/85 backdrop-blur-xl sticky top-0 z-40 flex justify-between items-center w-full px-6 py-4 shadow-ambient">
        <div className="flex items-center gap-2 text-primary">
          <Icon name="location_on" className="text-xl" />
          <span className="text-sm font-semibold tracking-tight">Киров, центр · 13:00</span>
        </div>
        <h1 className="text-xl font-bold font-headline text-primary">Food Concierge</h1>
      </header>

      <main className="flex-1 px-6 pt-12 pb-32">
        {/* Hero */}
        <section className="mb-10">
          <h2 className="text-5xl font-bold font-headline leading-tight tracking-tighter mb-3">
            Где сегодня поесть?
          </h2>
          <p className="text-lg text-on-surface-variant leading-relaxed max-w-[85%]">
            Подберём место и блюда под ваш запрос
          </p>
        </section>

        {/* Chips */}
        <section className="mb-10">
          <div className="flex flex-wrap gap-2">
            {quickScenarios.map((label) => (
              <Chip
                key={label}
                label={label}
                selected={selected.has(label)}
                onClick={() => toggle(label)}
              />
            ))}
          </div>
        </section>

        {/* Context + CTA */}
        <section className="space-y-6">
          <p className="text-xs uppercase tracking-widest font-semibold text-on-surface-variant/60 text-center">
            35 минут · рядом с офисом · без молочки
          </p>

          <button
            onClick={() => navigate('/clarifier')}
            className="w-full h-16 bg-gradient-to-br from-primary-container to-primary text-on-primary rounded-2xl text-lg font-bold shadow-lg flex items-center justify-center gap-3 active:scale-95 transition-transform"
          >
            Подобрать место
            <Icon name="restaurant" />
          </button>
        </section>
      </main>

      <BottomNav />
    </div>
  )
}
