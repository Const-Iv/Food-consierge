import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import Icon from '../components/Icon'
import Chip from '../components/Chip'
import { venues } from '../data/mock'

const overallOptions = [
  { emoji: '😊', label: 'Отлично' },
  { emoji: '😐', label: 'Нормально' },
  { emoji: '😕', label: 'Не подошло' },
]

const accuracyOptions = ['Точно попала', 'Частично', 'Не попала']

export default function Feedback() {
  const { id } = useParams()
  const navigate = useNavigate()
  const venue = venues.find((v) => v.id === Number(id)) || venues[0]

  const [overall, setOverall] = useState('Отлично')
  const [accuracy, setAccuracy] = useState('Точно попала')
  const [choice, setChoice] = useState('Набор 1')

  const choiceOptions = [
    venue.menuOptions?.[0]?.name || 'Набор 1',
    venue.menuOptions?.[1]?.name || 'Набор 2',
    'Другое',
    'Не пошёл',
  ]

  return (
    <div className="min-h-screen bg-surface">
      {/* Header */}
      <header className="flex items-center justify-between px-6 py-4 sticky top-0 z-50 bg-surface/80 backdrop-blur-md">
        <button onClick={() => navigate(-1)} className="p-2 -ml-2">
          <Icon name="arrow_back" className="text-primary" />
        </button>
        <h1 className="font-headline font-bold text-lg text-primary">Ваш Отзыв</h1>
        <div className="w-10" />
      </header>

      <main className="px-6 pt-4 pb-32">
        <h2 className="font-headline text-3xl font-bold mb-2">Как прошло?</h2>
        <p className="text-on-surface-variant mb-6">
          Ваше мнение помогает нам становиться лучше.
        </p>

        {/* Venue card */}
        <div className="flex items-center gap-4 bg-surface-low rounded-2xl p-4 mb-8 shadow-ambient">
          {venue.photo ? (
            <img src={venue.photo} alt={venue.name} className="w-12 h-12 rounded-full object-cover" />
          ) : (
            <div className="w-12 h-12 rounded-full bg-surface-high flex items-center justify-center">
              <Icon name="restaurant" className="text-primary" />
            </div>
          )}
          <div>
            <p className="font-semibold">{venue.name}</p>
            <p className="text-sm text-on-surface-variant">Сегодня, 13:40</p>
          </div>
        </div>

        {/* Q1: Overall */}
        <section className="mb-8">
          <h3 className="font-semibold mb-4">Как в целом?</h3>
          <div className="space-y-2">
            {overallOptions.map(({ emoji, label }) => (
              <button
                key={label}
                onClick={() => setOverall(label)}
                className={`w-full flex items-center gap-3 px-4 py-3 rounded-2xl text-left transition-all ${
                  overall === label
                    ? 'bg-secondary-container text-on-secondary-container shadow-ambient'
                    : 'bg-surface-low text-on-surface hover:bg-surface-mid'
                }`}
              >
                <span className="text-2xl">{emoji}</span>
                <span className="font-medium">{label}</span>
                {overall === label && <Icon name="check" className="ml-auto text-primary" />}
              </button>
            ))}
          </div>
        </section>

        {/* Q2: Accuracy */}
        <section className="mb-8">
          <h3 className="font-semibold mb-4">Рекомендация попала?</h3>
          <div className="flex flex-wrap gap-2">
            {accuracyOptions.map((option) => (
              <Chip
                key={option}
                label={option}
                selected={accuracy === option}
                onClick={() => setAccuracy(option)}
              />
            ))}
          </div>
        </section>

        {/* Q3: Choice */}
        <section className="mb-8">
          <h3 className="font-semibold mb-4">Что выбрали?</h3>
          <div className="flex flex-wrap gap-2">
            {choiceOptions.map((option) => (
              <Chip
                key={option}
                label={option}
                selected={choice === option}
                onClick={() => setChoice(option)}
              />
            ))}
          </div>
        </section>
      </main>

      {/* CTA */}
      <footer className="fixed bottom-0 left-0 right-0 max-w-md mx-auto p-6 bg-gradient-to-t from-surface via-surface/95 to-transparent">
        <button
          onClick={() => navigate('/')}
          className="w-full bg-primary text-on-primary py-4 rounded-2xl text-lg font-semibold shadow-ambient active:scale-[0.98] transition-transform"
        >
          Отправить
        </button>
        <button
          onClick={() => navigate('/')}
          className="w-full mt-2 py-3 text-on-surface-variant text-sm"
        >
          Пропустить
        </button>
      </footer>
    </div>
  )
}
