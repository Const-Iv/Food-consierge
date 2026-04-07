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
import Venues from './screens/Venues'
import Lunches from './screens/Lunches'
import SurveyModal from './components/SurveyModal'
import { getProfile, NotFoundError, recommend } from './api/client'

interface SurveyIntent {
  venueId: number
  venueName: string
  timestamp: number
}

function shouldShowSurvey(intent: SurveyIntent): boolean {
  const now = new Date()
  const hour = now.getHours()
  if (hour < 9 || hour >= 22) return false
  const elapsedHours = (Date.now() - intent.timestamp) / 3_600_000
  return elapsedHours >= 4
}

type Tab = 'search' | 'venues' | 'events' | 'lunches' | 'history' | 'profile'
type Screen = 'home' | 'clarifier' | 'loading' | 'results' | 'venue-detail' | 'feedback'

export default function App() {
  const [tab, setTab] = useState<Tab>('search')
  const [screen, setScreen] = useState<Screen>('home')
  const [result, setResult] = useState<{
    responseText: string
    venuesCount: number
    cards?: any[]
    primaryCount?: number
    venues?: Array<{ id?: number; name: string }>
  } | null>(null)
  const locationRef = useRef<{ lat: number; lon: number } | null>(null)
  const [selectedVenue, setSelectedVenue] = useState<{ id: number; card?: any } | null>(null)
  const [feedbackVenue, setFeedbackVenue] = useState<string>('')
  const [authChecked, setAuthChecked] = useState(false)
  const [needsOnboarding, setNeedsOnboarding] = useState(false)
  const [skipPhone, setSkipPhone] = useState(false)
  const [isGuest, setIsGuest] = useState(false)
  const [homeQuery, setHomeQuery] = useState('')
  const [clarifierQuery, setClarifierQuery] = useState('')
  const [currentQuery, setCurrentQuery] = useState('')
  const [surveyIntent, setSurveyIntent] = useState<SurveyIntent | null>(null)
  const [venueBackAction, setVenueBackAction] = useState<() => void>(() => () => setScreen('results'))

  useEffect(() => {
    getProfile()
      .then((profile) => {
        if (profile.is_guest === 1) setIsGuest(true)
        // Show onboarding if not done, OR if guest without preferences filled
        const profileEmpty = !profile.preferred_cuisines?.length && !profile.restrictions?.length && !profile.profile_notes
        if (!profile.onboarding_done || (profile.is_guest === 1 && profileEmpty)) {
          setSkipPhone(!!profile.phone || profile.is_guest === 1)
          setNeedsOnboarding(true)
        }
        setAuthChecked(true)
      })
      .catch((err) => {
        if (err instanceof NotFoundError) setNeedsOnboarding(true)
        setAuthChecked(true)
      })
  }, [])

  // Check for pending survey intent
  useEffect(() => {
    try {
      const raw = localStorage.getItem('fc_pending_intent')
      if (!raw) return
      const intent: SurveyIntent = JSON.parse(raw)
      if (shouldShowSurvey(intent)) setSurveyIntent(intent)
    } catch {
      localStorage.removeItem('fc_pending_intent')
    }
  }, [])

  const doSearch = async (query: string, lat: number, lon: number) => {
    setCurrentQuery(query)
    setScreen('loading')
    try {
      const data = await recommend(lat, lon, query)
      setResult({
        responseText: data.response_text || data.text || 'Не удалось получить рекомендации',
        venuesCount: data.venues_count ?? data.cards?.length ?? data.venues?.length ?? 0,
        cards: data.cards,
        primaryCount: data.primary_count ?? 3,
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
    setVenueBackAction(() => () => setScreen('results'))
    setScreen('venue-detail')
    // Save intent for post-visit survey
    if (card?.name) {
      const intent: SurveyIntent = { venueId, venueName: card.name, timestamp: Date.now() }
      localStorage.setItem('fc_pending_intent', JSON.stringify(intent))
    }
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
        <div className="flex items-center justify-center min-h-screen bg-[#180F0B]">
          <div className="animate-spin w-8 h-8 border-2 border-[#C0392B] border-t-transparent rounded-full" />
        </div>
      )
    }

    if (needsOnboarding) {
      return <Onboarding onComplete={() => setNeedsOnboarding(false)} skipPhone={skipPhone} />
    }

    // VenueDetail & Feedback can be opened from any tab, so check first
    if (screen === 'venue-detail' && selectedVenue) {
      return (
        <VenueDetail
          venueId={selectedVenue.id}
          card={selectedVenue.card}
          currentQuery={currentQuery}
          onBack={venueBackAction}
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

    if (tab === 'profile') return <Profile />
    if (tab === 'venues') {
      return (
        <Venues
          onOpenVenue={(venueId) => {
            setSelectedVenue({ id: venueId })
            setVenueBackAction(() => () => setTab('venues'))
            setScreen('venue-detail')
          }}
        />
      )
    }
    if (tab === 'events') {
      return (
        <Events
          onOpenVenue={(venueId) => {
            setSelectedVenue({ id: venueId })
            setVenueBackAction(() => () => setTab('events'))
            setScreen('venue-detail')
          }}
        />
      )
    }
    if (tab === 'lunches') {
      return (
        <Lunches
          onOpenVenue={(venueId) => {
            setSelectedVenue({ id: venueId })
            setVenueBackAction(() => () => setTab('lunches'))
            setScreen('venue-detail')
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
        <div className="flex items-center justify-center min-h-screen bg-[#180F0B]">
          <div className="text-center">
            <div className="animate-spin w-10 h-10 border-2 border-[#C0392B] border-t-transparent rounded-full mx-auto mb-4" />
            <p className="font-['Manrope'] text-lg text-[#adaaaa] italic">Подбираю варианты...</p>
          </div>
        </div>
      )
    }

    if (screen === 'results' && result) {
      return (
        <Results
          {...result}
          onBack={() => setScreen('home')}
          onOpenVenue={handleOpenVenue}
          onOpenFeedback={handleOpenFeedback}
          isGuest={isGuest}
          onStartOnboarding={() => {
            setSkipPhone(true)
            setNeedsOnboarding(true)
          }}
        />
      )
    }

    return <Home onSearch={handleSearch} initialQuery={homeQuery} onQueryConsumed={() => setHomeQuery('')} />
  }

  const showNav = !needsOnboarding && authChecked

  const handleSurveyClose = () => {
    localStorage.removeItem('fc_pending_intent')
    setSurveyIntent(null)
  }

  return (
    <div className="min-h-screen bg-[#180F0B]">
      <div className="pb-24">{renderContent()}</div>

      {surveyIntent && <SurveyModal intent={surveyIntent} onClose={handleSurveyClose} />}

      {showNav && (
        <nav className="fixed bottom-6 left-1/2 -translate-x-1/2 w-[92%] z-50 flex justify-around items-center h-18 px-4 bg-[#1a0e0b]/80 backdrop-blur-2xl rounded-full shadow-[0_20px_40px_rgba(0,0,0,0.5)]">
          <NavButton
            icon="explore"
            label="Поиск"
            active={tab === 'search'}
            onClick={() => switchTab('search')}
          />
          {/* Места временно скрыты */}
          <NavButton
            icon="event"
            label="Афиша"
            active={tab === 'events'}
            onClick={() => switchTab('events')}
          />
          <NavButton
            icon="lunch_dining"
            label="Ланчи"
            active={tab === 'lunches'}
            onClick={() => switchTab('lunches')}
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
      className={`flex flex-col items-center justify-center px-3 py-1 rounded-lg transition-all duration-200 active:scale-90 ${
        active
          ? 'text-[#C0392B]'
          : 'text-[#ababab] hover:text-[#d0cdcd]'
      }`}
    >
      <span
        className="material-symbols-outlined"
        style={active ? { fontVariationSettings: "'FILL' 1, 'wght' 400, 'GRAD' 0, 'opsz' 24" } : undefined}
      >
        {icon}
      </span>
      <span className={`text-[10px] uppercase tracking-widest font-semibold mt-0.5 ${active ? 'text-[#C0392B]' : 'text-[#ababab]'}`}>
        {label}
      </span>
    </button>
  )
}
