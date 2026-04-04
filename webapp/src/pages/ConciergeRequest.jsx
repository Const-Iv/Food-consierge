import { useNavigate } from 'react-router-dom'
import { useState, useEffect } from 'react'
import BottomNav from '../components/BottomNav'

const DEFAULT_LAT = 58.6035
const DEFAULT_LON = 49.6668

function getSavedLocations() {
  try {
    const raw = localStorage.getItem('fc_preferences_parsed')
    if (!raw) return { locations: [], restrictions: '' }
    const parsed = JSON.parse(raw)
    return {
      locations: parsed.locations || [],
      restrictions: parsed.restrictions || '',
    }
  } catch {
    return { locations: [], restrictions: '' }
  }
}

function getSavedCoords() {
  try {
    const raw = localStorage.getItem('fc_location')
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (parsed.lat && parsed.lon) return parsed
    return null
  } catch {
    return null
  }
}

export default function ConciergeRequest() {
  const navigate = useNavigate()

  const [lat, setLat] = useState(null)
  const [lon, setLon] = useState(null)
  const [geoStatus, setGeoStatus] = useState('idle') // idle | loading | done | error
  const [locationText, setLocationText] = useState('')
  const [query, setQuery] = useState('')
  const [timeOption, setTimeOption] = useState(null) // '45' | '60+'
  const [savedLocations, setSavedLocations] = useState([])
  const [restrictions, setRestrictions] = useState('')

  useEffect(() => {
    const { locations, restrictions: rest } = getSavedLocations()
    setSavedLocations(locations)
    setRestrictions(rest)

    const coords = getSavedCoords()
    if (coords) {
      setLat(coords.lat)
      setLon(coords.lon)
    }
  }, [])

  function handleGeolocate() {
    if (!navigator.geolocation) {
      setGeoStatus('error')
      return
    }
    setGeoStatus('loading')
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(pos.coords.latitude)
        setLon(pos.coords.longitude)
        setGeoStatus('done')
        setLocationText('')
      },
      () => {
        setGeoStatus('error')
      },
      { enableHighAccuracy: true, timeout: 10000 }
    )
  }

  function handleLocationPill(loc) {
    setLocationText(loc.address || loc.name || '')
    if (loc.lat && loc.lon) {
      setLat(loc.lat)
      setLon(loc.lon)
    }
  }

  function handleSubmit() {
    const timeSuffix = timeOption === '45' ? ', быстрый перекус до 45 мин' : timeOption === '60+' ? ', спокойный обед 60+ мин' : ''
    const finalQuery = (query || '').trim() + timeSuffix

    const finalLat = lat ?? DEFAULT_LAT
    const finalLon = lon ?? DEFAULT_LON

    navigate('/results', {
      state: {
        query: finalQuery,
        lat: finalLat,
        lon: finalLon,
        budgetMax: null,
      },
    })
  }

  return (
    <div className="min-h-screen bg-surface pb-36">
      {/* Header */}
      <header className="bg-surface flex justify-between items-center w-full px-6 py-4 sticky top-0 z-50 shadow-[0_2px_8px_rgba(29,29,3,0.04)]">
        <div className="w-10 h-10 rounded-full bg-surface-container-highest flex items-center justify-center">
          <span className="material-symbols-outlined text-on-surface-variant">person</span>
        </div>
        <h1 className="font-headline font-bold text-2xl tracking-tight text-primary">Тур-де-Кафе</h1>
        <button className="text-on-surface-variant hover:opacity-80 transition-opacity active:scale-95">
          <span className="material-symbols-outlined">notifications</span>
        </button>
      </header>

      <div className="flex items-center justify-center gap-2 px-6 pt-2">
        <span className="text-xs font-bold text-on-surface-variant uppercase tracking-widest">Шаг 10 • Запрос</span>
      </div>

      <main className="px-6 pt-6 max-w-md mx-auto space-y-6">
        {/* Headline */}
        <h2 className="text-3xl font-bold text-on-background font-headline">Что нужно сейчас?</h2>

        {/* 1. Location section */}
        <section className="bg-surface-container-low rounded-[1rem] p-5 shadow-[0_4px_16px_rgba(29,29,3,0.04)]">
          <label className="text-sm font-semibold text-on-surface-variant uppercase tracking-wider mb-3 block">
            Откуда вы?
          </label>

          <div className="flex flex-wrap gap-2 mb-3">
            <button
              onClick={handleGeolocate}
              disabled={geoStatus === 'loading'}
              className="flex items-center gap-1.5 px-4 py-2 rounded-full text-sm font-medium bg-primary text-on-primary active:scale-95 transition-all disabled:opacity-60"
            >
              <span className="material-symbols-outlined text-[18px]">my_location</span>
              {geoStatus === 'loading' ? 'Ищу...' : geoStatus === 'done' ? 'Определено' : 'Определить по GPS'}
            </button>

            {[
              { label: 'Дом', icon: 'home', saved: savedLocations.find(l => (l.name || l.label || '').toLowerCase() === 'дом') },
              { label: 'Работа', icon: 'work', saved: savedLocations.find(l => (l.name || l.label || '').toLowerCase() === 'работа') },
            ].map(({ label, icon, saved }) => (
              <button
                key={label}
                onClick={() => saved ? handleLocationPill(saved) : setLocationText(label)}
                className="flex items-center gap-1.5 px-4 py-2 rounded-full text-sm font-medium bg-surface-container text-on-surface-variant hover:bg-surface-container-highest active:scale-95 transition-all"
              >
                <span className="material-symbols-outlined text-[18px]">{icon}</span>
                {label}
              </button>
            ))}
          </div>

          {geoStatus === 'error' && (
            <p className="text-xs text-error mb-2">Не удалось определить местоположение</p>
          )}

          <input
            type="text"
            value={locationText}
            onChange={(e) => setLocationText(e.target.value)}
            placeholder="Или введите адрес"
            className="w-full px-4 py-3 rounded-[0.75rem] bg-surface-container text-on-surface text-sm placeholder:text-on-surface-variant/50 outline-none focus:ring-2 focus:ring-primary/30 transition-all"
          />
        </section>

        {/* 2. Request section */}
        <section className="bg-surface-container-low rounded-[1rem] p-5 shadow-[0_4px_16px_rgba(29,29,3,0.04)]">
          <label className="text-sm font-semibold text-on-surface-variant uppercase tracking-wider mb-3 block">
            Что хотите?
          </label>

          <textarea
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Быстрый обед без молочки рядом с работой..."
            rows={3}
            className="w-full px-4 py-3 rounded-[0.75rem] bg-surface-container text-on-surface text-sm placeholder:text-on-surface-variant/50 outline-none focus:ring-2 focus:ring-primary/30 transition-all resize-none"
          />

          {restrictions && !query && (
            <p className="mt-2 text-xs text-on-surface-variant italic">
              Ваши ограничения: {restrictions}
            </p>
          )}
        </section>

        {/* 3. Time section */}
        <section className="bg-surface-container-low rounded-[1rem] p-5 shadow-[0_4px_16px_rgba(29,29,3,0.04)]">
          <label className="text-sm font-semibold text-on-surface-variant uppercase tracking-wider mb-3 block">
            Сколько времени?
          </label>

          <div className="grid grid-cols-2 gap-3">
            <button
              onClick={() => setTimeOption('45')}
              className={`flex flex-col items-center gap-1 p-4 rounded-[1rem] transition-all active:scale-95 ${
                timeOption === '45'
                  ? 'border-2 border-primary bg-surface-container-highest'
                  : 'border-2 border-transparent bg-surface-container'
              }`}
            >
              <span className="material-symbols-outlined text-primary text-2xl">timer</span>
              <span className="font-bold text-on-surface text-lg">45 мин</span>
              <span className="text-xs text-on-surface-variant">Быстрый перекус</span>
            </button>

            <button
              onClick={() => setTimeOption('60+')}
              className={`flex flex-col items-center gap-1 p-4 rounded-[1rem] transition-all active:scale-95 ${
                timeOption === '60+'
                  ? 'border-2 border-primary bg-surface-container-highest'
                  : 'border-2 border-transparent bg-surface-container'
              }`}
            >
              <span className="material-symbols-outlined text-primary text-2xl">restaurant</span>
              <span className="font-bold text-on-surface text-lg">60+ мин</span>
              <span className="text-xs text-on-surface-variant">Спокойный обед</span>
            </button>
          </div>
        </section>

        {/* Submit button */}
        <button
          onClick={handleSubmit}
          className="w-full py-5 bg-gradient-to-r from-primary to-primary-container text-on-primary font-bold rounded-full shadow-[0_8px_32px_rgba(159,64,45,0.3)] active:scale-95 transition-transform flex items-center justify-center gap-3 text-lg"
        >
          <span>Найти варианты</span>
          <span className="material-symbols-outlined">search</span>
        </button>
      </main>

      <BottomNav />
    </div>
  )
}
