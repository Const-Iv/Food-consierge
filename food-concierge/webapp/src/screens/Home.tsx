import { useState, useEffect } from 'react'
import { getProfile } from '../api/client'
import type { UserProfile } from '../api/client'

const CHIPS = [
  'Быстро поесть', 'До 1000₽', 'Для встречи',
  'Без молочки', 'С собой', 'Рядом',
]

interface HomeProps {
  onSearch: (query: string, lat: number, lon: number) => void
}

function getTgLocationManager(): any {
  try { return (window as any).Telegram?.WebApp?.LocationManager } catch { return null }
}

export default function Home({ onSearch }: HomeProps) {
  const [query, setQuery] = useState('')
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [geoError, setGeoError] = useState('')

  useEffect(() => {
    getProfile().then(setProfile).catch(() => {})
  }, [])

  const requestGeoAndSearch = (q: string) => {
    setGeoError('')
    const lm = getTgLocationManager()

    if (lm) {
      // Telegram LocationManager API (Bot API 8.0+)
      const tryGetLocation = () => {
        lm.getLocation((loc: any) => {
          if (loc) {
            onSearch(q, loc.latitude, loc.longitude)
          } else {
            setGeoError('Разреши доступ к геолокации в настройках Telegram')
          }
        })
      }

      if (lm.isInited) {
        tryGetLocation()
      } else {
        lm.init(() => tryGetLocation())
      }
    } else if (navigator.geolocation) {
      // Fallback: standard browser geolocation
      navigator.geolocation.getCurrentPosition(
        pos => onSearch(q, pos.coords.latitude, pos.coords.longitude),
        () => setGeoError('Не удалось определить геолокацию. Разреши доступ к местоположению.'),
        { timeout: 10000 },
      )
    } else {
      setGeoError('Геолокация недоступна')
    }
  }

  const searchFromSaved = (lat: number | null, lon: number | null, address: string | null, q: string) => {
    if (lat != null && lon != null) {
      onSearch(q, lat, lon)
    } else if (address) {
      requestGeoAndSearch(`${q} рядом с ${address}`)
    } else {
      requestGeoAndSearch(q)
    }
  }

  const hasHome = !!profile?.home_address
  const hasWork = !!profile?.work_address

  return (
    <div className="p-4">
      <h1 className="text-2xl font-bold text-[#9f402d] mb-2">Food Concierge</h1>
      <p className="text-gray-600 mb-6">Где сегодня поесть?</p>

      <input
        type="text"
        placeholder="Хочу бургер рядом..."
        value={query}
        onChange={e => setQuery(e.target.value)}
        className="w-full p-3 rounded-lg border border-gray-300 mb-4"
      />

      <button
        onClick={() => requestGeoAndSearch(query || 'посоветуй что поесть')}
        className="w-full bg-[#9f402d] text-white p-3 rounded-lg font-bold mb-4"
      >
        Подобрать
      </button>

      {geoError && (
        <p className="text-red-500 text-sm mb-3 text-center">{geoError}</p>
      )}

      {(hasHome || hasWork) && (
        <div className="flex gap-2 mb-4">
          {hasHome && (
            <button
              onClick={() => searchFromSaved(
                profile!.home_lat, profile!.home_lon, profile!.home_address,
                query || 'посоветуй что поесть',
              )}
              className="flex-1 flex items-center justify-center gap-1 py-2 px-3 rounded-lg border border-gray-300 text-sm text-gray-700 bg-white"
            >
              🏠 Дом
            </button>
          )}
          {hasWork && (
            <button
              onClick={() => searchFromSaved(
                profile!.work_lat, profile!.work_lon, profile!.work_address,
                query || 'посоветуй что поесть',
              )}
              className="flex-1 flex items-center justify-center gap-1 py-2 px-3 rounded-lg border border-gray-300 text-sm text-gray-700 bg-white"
            >
              💼 Работа
            </button>
          )}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {CHIPS.map(chip => (
          <button key={chip} onClick={() => requestGeoAndSearch(chip)}
            className="px-3 py-2 rounded-full bg-[#fefccf] border border-[#795900] text-sm">
            {chip}
          </button>
        ))}
      </div>
    </div>
  )
}
