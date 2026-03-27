import { useState, useRef } from 'react'
import Home from './screens/Home'
import Results from './screens/Results'
import Clarifier from './screens/Clarifier'
import VenueDetail from './screens/VenueDetail'
import Feedback from './screens/Feedback'
import { recommend } from './api/client'

type Screen = 'home' | 'clarifier' | 'loading' | 'results' | 'venue-detail' | 'feedback'

export default function App() {
  const [screen, setScreen] = useState<Screen>('home')
  const [result, setResult] = useState<{ responseText: string; venuesCount: number; venues?: Array<{ id?: number; name: string }> } | null>(null)
  const locationRef = useRef<{ lat: number; lon: number } | null>(null)
  const [selectedVenue, setSelectedVenue] = useState<{ id: number; fitExplanation?: string } | null>(null)
  const [feedbackVenue, setFeedbackVenue] = useState<string>('')

  const doSearch = async (query: string, lat: number, lon: number) => {
    setScreen('loading')
    try {
      const data = await recommend(lat, lon, query)
      setResult({
        responseText: data.response_text || data.text || 'Не удалось получить рекомендации',
        venuesCount: data.venues_count ?? data.venues?.length ?? 0,
        venues: data.venues,
      })
      setScreen('results')
    } catch {
      setResult({ responseText: 'Ошибка при загрузке', venuesCount: 0 })
      setScreen('results')
    }
  }

  const handleSearch = (query: string, lat: number, lon: number) => {
    const isGeneric = !query || query === 'посоветуй что поесть'
    if (isGeneric) {
      locationRef.current = { lat, lon }
      setScreen('clarifier')
      return
    }
    doSearch(query, lat, lon)
  }

  const handleClarifierComplete = (query: string) => {
    const loc = locationRef.current
    if (loc) {
      doSearch(query, loc.lat, loc.lon)
    }
  }

  const handleOpenVenue = (venueId: number, fitExplanation?: string) => {
    setSelectedVenue({ id: venueId, fitExplanation })
    setScreen('venue-detail')
  }

  const handleOpenFeedback = (venueName: string) => {
    setFeedbackVenue(venueName)
    setScreen('feedback')
  }

  if (screen === 'clarifier') {
    return (
      <Clarifier
        onComplete={handleClarifierComplete}
        onBack={() => setScreen('home')}
      />
    )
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

  if (screen === 'venue-detail' && selectedVenue) {
    return (
      <VenueDetail
        venueId={selectedVenue.id}
        fitExplanation={selectedVenue.fitExplanation}
        onBack={() => setScreen('results')}
      />
    )
  }

  if (screen === 'feedback') {
    return (
      <Feedback
        venueName={feedbackVenue}
        onComplete={() => setScreen('results')}
        onBack={() => setScreen('results')}
      />
    )
  }

  if (screen === 'results' && result) {
    return (
      <Results
        {...result}
        onBack={() => setScreen('home')}
        onOpenVenue={handleOpenVenue}
        onOpenFeedback={handleOpenFeedback}
      />
    )
  }

  return <Home onSearch={handleSearch} />
}
