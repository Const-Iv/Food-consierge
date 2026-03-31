import { useState, useRef, useEffect } from 'react'
import Home from './screens/Home'
import Results from './screens/Results'
import Clarifier from './screens/Clarifier'
import VenueDetail from './screens/VenueDetail'
import Feedback from './screens/Feedback'
import Profile from './screens/Profile'
import History from './screens/History'
import Onboarding from './screens/Onboarding'
import { getProfile, NotFoundError, recommend } from './api/client'

type Tab = 'search' | 'history' | 'profile'
type Screen = 'home' | 'clarifier' | 'loading' | 'results' | 'venue-detail' | 'feedback'

export default function App() {
  const [tab, setTab] = useState<Tab>('search')
  const [screen, setScreen] = useState<Screen>('home')
  const [result, setResult] = useState<{
    responseText: string
    venuesCount: number
    cards?: any[]
    venues?: Array<{ id?: number; name: string }>
  } | null>(null)
  const locationRef = useRef<{ lat: number; lon: number } | null>(null)
  const [selectedVenue, setSelectedVenue] = useState<{ id: number; fitExplanation?: string } | null>(null)
  const [feedbackVenue, setFeedbackVenue] = useState<string>('')
  const [authChecked, setAuthChecked] = useState(false)
  const [needsOnboarding, setNeedsOnboarding] = useState(false)

  useEffect(() => {
    getProfile()
      .then(() => {
        setAuthChecked(true)
      })
      .catch((err) => {
        if (err instanceof NotFoundError) {
          setNeedsOnboarding(true)
        }
        setAuthChecked(true)
      })
  }, [])

  const doSearch = async (query: string, lat: number, lon: number) => {
    setScreen('loading')
    try {
      const data = await recommend(lat, lon, query)
      setResult({
        responseText: data.response_text || data.text || 'Не удалось получить рекомендации',
        venuesCount: data.venues_count ?? data.cards?.length ?? data.venues?.length ?? 0,
        cards: data.cards,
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

  const switchTab = (t: Tab) => {
    setTab(t)
    if (t === 'search') setScreen('home')
  }

  // ── Render active tab content ──

  const renderContent = () => {
    if (!authChecked) {
      return (
        <div className="flex items-center justify-center min-h-screen">
          <div className="animate-spin w-8 h-8 border-4 border-[var(--terracotta)] border-t-transparent rounded-full" />
        </div>
      )
    }

    if (needsOnboarding) {
      return <Onboarding onComplete={() => setNeedsOnboarding(false)} />
    }

    if (tab === 'profile') return <Profile />
    if (tab === 'history') {
      return (
        <History
          onRepeat={(query) => {
            switchTab('search')
            // Request location and search with the repeated query
            if (navigator.geolocation) {
              navigator.geolocation.getCurrentPosition(
                (pos) => doSearch(query, pos.coords.latitude, pos.coords.longitude),
                () => { /* ignore */ },
              )
            }
          }}
        />
      )
    }

    // Search tab — state machine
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

  return (
    <div className="min-h-screen flex flex-col">
      <div className="flex-1">{renderContent()}</div>

      {/* Bottom navigation */}
      <nav className="fixed bottom-0 left-0 right-0 bg-white border-t border-gray-200 flex">
        <TabButton
          label="Подобрать"
          icon="🍽"
          active={tab === 'search'}
          onClick={() => switchTab('search')}
        />
        <TabButton
          label="История"
          icon="📋"
          active={tab === 'history'}
          onClick={() => switchTab('history')}
        />
        <TabButton
          label="Профиль"
          icon="👤"
          active={tab === 'profile'}
          onClick={() => switchTab('profile')}
        />
      </nav>
    </div>
  )
}

function TabButton({ label, icon, active, onClick }: { label: string; icon: string; active: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className={`flex-1 flex flex-col items-center py-2 text-xs transition-colors ${
        active ? 'text-[var(--terracotta)]' : 'text-gray-400'
      }`}
    >
      <span className="text-lg mb-0.5">{icon}</span>
      <span>{label}</span>
    </button>
  )
}
