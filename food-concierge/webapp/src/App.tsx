import { useState } from 'react'
import Home from './screens/Home'
import Results from './screens/Results'
import { recommend } from './api/client'

type Screen = 'home' | 'loading' | 'results'

export default function App() {
  const [screen, setScreen] = useState<Screen>('home')
  const [result, setResult] = useState<{ responseText: string; venuesCount: number } | null>(null)

  const handleSearch = async (query: string, lat: number, lon: number) => {
    setScreen('loading')
    try {
      const data = await recommend(lat, lon, query)
      setResult({
        responseText: data.response_text || 'Не удалось получить рекомендации',
        venuesCount: data.venues_count || 0,
      })
      setScreen('results')
    } catch {
      setResult({ responseText: 'Ошибка при загрузке', venuesCount: 0 })
      setScreen('results')
    }
  }

  if (screen === 'loading') {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="text-center">
          <div className="animate-spin w-8 h-8 border-4 border-[#9f402d] border-t-transparent rounded-full mx-auto mb-4" />
          <p className="text-gray-600">Подбираю варианты...</p>
        </div>
      </div>
    )
  }

  if (screen === 'results' && result) {
    return <Results {...result} onBack={() => setScreen('home')} />
  }

  return <Home onSearch={handleSearch} />
}
