import { useState } from 'react'
import WebApp from '@twa-dev/sdk'

const CHIPS = [
  'Быстро поесть', 'До 1000₽', 'Для встречи',
  'Без молочки', 'С собой', 'Рядом',
]

interface HomeProps {
  onSearch: (query: string, lat: number, lon: number) => void
}

export default function Home({ onSearch }: HomeProps) {
  const [query, setQuery] = useState('')

  const requestLocation = (q: string) => {
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => onSearch(q, pos.coords.latitude, pos.coords.longitude),
        () => WebApp.showAlert('Не удалось определить геолокацию'),
      )
    }
  }

  return (
    <div className="p-4">
      <h1 className="text-2xl font-bold text-[#9f402d] mb-2">Food Concierge</h1>
      <p className="text-gray-600 mb-6">Где сегодня поесть?</p>
      <input
        type="text"
        placeholder="Хочу бургер рядом..."
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="w-full p-3 rounded-lg border border-gray-300 mb-4"
      />
      <button
        onClick={() => requestLocation(query || 'посоветуй что поесть')}
        className="w-full bg-[#9f402d] text-white p-3 rounded-lg font-bold mb-6"
      >
        Подобрать
      </button>
      <div className="flex flex-wrap gap-2">
        {CHIPS.map((chip) => (
          <button key={chip} onClick={() => requestLocation(chip)}
            className="px-3 py-2 rounded-full bg-[#fefccf] border border-[#795900] text-sm">
            {chip}
          </button>
        ))}
      </div>
    </div>
  )
}
