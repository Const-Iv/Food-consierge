import { Routes, Route } from 'react-router-dom'
import Home from './pages/Home'
import Clarifier from './pages/Clarifier'
import Results from './pages/Results'
import VenueDetail from './pages/VenueDetail'
import Feedback from './pages/Feedback'

export default function App() {
  return (
    <div className="w-full max-w-md mx-auto min-h-screen relative">
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/clarifier" element={<Clarifier />} />
        <Route path="/results" element={<Results />} />
        <Route path="/venue/:id" element={<VenueDetail />} />
        <Route path="/feedback/:id" element={<Feedback />} />
      </Routes>
    </div>
  )
}
