import { Routes, Route } from 'react-router-dom'
import { useState, useEffect } from 'react'
import Home from './pages/Home'
import Clarifier from './pages/Clarifier'
import Results from './pages/Results'
import VenueDetail from './pages/VenueDetail'
import Feedback from './pages/Feedback'
import Profile from './pages/Profile'
import PhoneLogin from './pages/PhoneLogin'
import TimeSelection from './pages/TimeSelection'
import Consents from './pages/Consents'
import Welcome from './pages/Welcome'
import GeoPermission from './pages/GeoPermission'
import SaveSettings from './pages/SaveSettings'
import PreferencesInput from './pages/PreferencesInput'
import ProfileConfirmation from './pages/ProfileConfirmation'
import ConciergeRequest from './pages/ConciergeRequest'
import SurveyModal from './components/SurveyModal'

function shouldShowSurvey(intent) {
  if (!intent) return false
  const now = new Date()
  const hour = now.getHours()
  if (hour < 9 || hour >= 22) return false          // ночь — не беспокоим
  const elapsedHours = (Date.now() - intent.timestamp) / 3_600_000
  return elapsedHours >= 4
}

export default function App() {
  const [surveyIntent, setSurveyIntent] = useState(null)

  useEffect(() => {
    try {
      const raw = localStorage.getItem('fc_pending_intent')
      if (!raw) return
      const intent = JSON.parse(raw)
      if (shouldShowSurvey(intent)) setSurveyIntent(intent)
    } catch {
      localStorage.removeItem('fc_pending_intent')
    }
  }, [])

  const handleSurveyClose = () => {
    localStorage.removeItem('fc_pending_intent')
    setSurveyIntent(null)
  }

  return (
    <div className="w-full max-w-md mx-auto min-h-screen relative">
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/clarifier" element={<Clarifier />} />
        <Route path="/results" element={<Results />} />
        <Route path="/venue/:id" element={<VenueDetail />} />
        <Route path="/feedback/:id" element={<Feedback />} />
        <Route path="/profile" element={<Profile />} />
        <Route path="/history" element={<Home />} />
        <Route path="/welcome" element={<Welcome />} />
        <Route path="/onboarding/geo" element={<GeoPermission />} />
        <Route path="/onboarding/time" element={<TimeSelection />} />
        <Route path="/onboarding/save" element={<SaveSettings />} />
        <Route path="/onboarding/login" element={<PhoneLogin />} />
        <Route path="/onboarding/consents" element={<Consents />} />
        <Route path="/onboarding/preferences" element={<PreferencesInput />} />
        <Route path="/onboarding/confirm" element={<ProfileConfirmation />} />
        <Route path="/concierge" element={<ConciergeRequest />} />
      </Routes>
      {surveyIntent && <SurveyModal intent={surveyIntent} onClose={handleSurveyClose} />}
    </div>
  )
}
