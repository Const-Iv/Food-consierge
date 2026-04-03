import { useState, useRef, useEffect } from 'react'
import Home from './screens/Home'
import Results from './screens/Results'
import Clarifier from './screens/Clarifier'
import VenueDetail from './screens/VenueDetail'
import Feedback from './screens/Feedback'
import Profile from './screens/Profile'
import History from './screens/History'
import Onboarding from './screens/Onboarding'
import Events from './screens/Events'
import { getProfile, NotFoundError, recommend } from './api/client'

type Tab = 'search' | 'events' | 'history' | 'profile'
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
  const [selectedVenue, setSelectedVenue] = useState<{ id: number; card?: any } | null>(null)
  const [feedbackVenue, setFeedbackVenue] = useState<string>('')
  const [authChecked, setAuthChecked] = useState(false)
  const [needsOnboarding, setNeedsOnboarding] = useState(false)
  const [skipPhone, setSkipPhone] = useState(false)
  const [homeQuery, setHomeQuery] = useState('')
  const [clarifierQuery, setClarifierQuery] = useState('')

  useEffect(() => {
    getProfile()
      .then((profile) => {
        if (!profile.onboarding_done) {
          setSkipPhone(true)
          setNeedsOnboarding(true)
        }
        setAuthChecked(true)
      })
      .catch((err) => {
        if (err instanceof NotFoundError) setNeedsOnboarding(true)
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
      setClarifierQuery('')
      setScreen('clarifier')
      return
    }
    doSearch(query, lat, lon)
  }

  const handleClarifierComplete = (query: string) => {
    const loc = locationRef.current
    if (loc) doSearch(query, loc.lat, loc.lon)
  }

  const handleOpenVenue = (venueId: number, card?: any) => {
    setSelectedVenue({ id: venueId, card })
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

  const renderContent = () => {
    if (!authChecked) {
      return (
        <div className="flex items-center justify-center min-h-screen bg-[#181210]">
          <div className="animate-spin w-8 h-8 border-2 border-[#e6c097] border-t-transparent rounded-full" />
        </div>
      )
    }

    if (needsOnboarding) {
      return <Onboarding onComplete={() => setNeedsOnboarding(false)} skipPhone={skipPhone} />
    }

    if (tab === 'profile') return <Profile />
    if (tab === 'events') {
      return (
        <Events
          onOpenVenue={(venueId) => {
            setSelectedVenue({ id: venueId })
            setScreen('venue-detail')
            setTab('search')
          }}
        />
      )
    }
    if (tab === 'history') {
      return (
        <History
          onRepeat={(query) => {
            setHomeQuery(query)
            switchTab('search')
          }}
        />
      )
    }

    if (screen === 'clarifier') {
      return (
        <Clarifier
          initialQuery={clarifierQuery}
          onComplete={handleClarifierComplete}
          onBack={() => setScreen('home')}
        />
      )
    }

    if (screen === 'loading') {
      return (
        <div className="flex items-center justify-center min-h-screen bg-[#181210]">
          <div className="text-center">
            <div className="animate-spin w-10 h-10 border-2 border-[#e6c097] border-t-transparent rounded-full mx-auto mb-4" />
            <p className="font-['Noto_Serif'] text-lg text-[#d2c4b8] italic">Подбираю варианты...</p>
          </div>
        </div>
      )
    }

    if (screen === 'venue-detail' && selectedVenue) {
      return (
        <VenueDetail
          venueId={selectedVenue.id}
          card={selectedVenue.card}
          onBack={() => setScreen('results')}
          onOpenFeedback={handleOpenFeedback}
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

    return <Home onSearch={handleSearch} initialQuery={homeQuery} onQueryConsumed={() => setHomeQuery('')} />
  }

  const showNav = !needsOnboarding && authChecked

  return (
    <div className="min-h-screen bg-[#181210]">
      <div className="pb-32">{renderContent()}</div>

      {showNav && (
        <nav className="fixed bottom-0 left-0 right-0 z-50 flex justify-around items-center px-6 pb-8 pt-3 glass-nav shadow-[0_-1px_0_rgba(79,69,60,0.4)]">
          <NavButton
            icon="explore"
            label="Поиск"
            active={tab === 'search'}
            onClick={() => switchTab('search')}
          />
          <NavButton
            icon="event"
            label="Афиша"
            active={tab === 'events'}
            onClick={() => switchTab('events')}
          />
          <NavButton
            icon="history"
            label="История"
            active={tab === 'history'}
            onClick={() => switchTab('history')}
          />
          <NavButton
            icon="person"
            label="Профиль"
            active={tab === 'profile'}
            onClick={() => switchTab('profile')}
          />
        </nav>
      )}
    </div>
  )
}

function NavButton({
  icon,
  label,
  active,
  onClick,
}: {
  icon: string
  label: string
  active: boolean
  onClick: () => void
}) {
  return (
    <button
      onClick={onClick}
      className={`flex flex-col items-center justify-center px-5 py-2 rounded-lg transition-all duration-200 active:scale-90 ${
        active
          ? 'text-[#e6c097]'
          : 'text-[#9b8f83] hover:text-[#d2c4b8]'
      }`}
    >
      <span
        className="material-symbols-outlined"
        style={active ? { fontVariationSettings: "'FILL' 1, 'wght' 400, 'GRAD' 0, 'opsz' 24" } : undefined}
      >
        {icon}
      </span>
      <span className={`text-[10px] uppercase tracking-widest font-semibold mt-0.5 ${active ? 'text-[#e6c097]' : 'text-[#9b8f83]'}`}>
        {label}
      </span>
    </button>
  )
}
