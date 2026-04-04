import { useState, useEffect } from 'react'
import { getProfile, geocodeAddress, getWeather } from '../api/client'
import type { UserProfile, WeatherData } from '../api/client'
import { quickScenarios } from '../data/scenarios'

function getWeatherEmoji(condition: string, temp: number): string {
  if (condition === 'snowy') return '❄️'
  if (condition === 'rainy') return '🌧'
  if (temp < 0) return '❄️'
  if (condition === 'sunny' && temp > 20) return '☀️'
  if (condition === 'sunny') return '🌤'
  return '🌥'
}

function getWeatherHint(condition: string, temp: number): string {
  if (condition === 'rainy') {
    if (temp < 5) return 'Согреться горячим супом'
    return 'Идеально для горячего чая и уютного места'
  }
  if (condition === 'snowy') return 'Согреться глинтвейном?'
  if (temp < 0) return 'Согреться горячим супом или какао'
  if (temp >= 0 && temp < 10) return 'Идеально для горячего супа'
  if (temp >= 10 && temp < 20) {
    if (condition === 'sunny') return 'Отличный день для веранды'
    return 'Хорошая погода для прогулки до кафе'
  }
  if (condition === 'sunny') return 'Время для лёгкого салата и веранды'
  return 'Время для лёгкого салата'
}

function getWeatherSearchQuery(condition: string, temp: number): string {
  if (condition === 'rainy') return 'уютное место, горячее'
  if (condition === 'snowy' || temp < 0) return 'горячий суп, согреться'
  if (temp >= 0 && temp < 10) return 'горячий суп'
  if (temp >= 10 && temp < 20 && condition === 'sunny') return 'веранда'
  if (temp >= 20) return 'лёгкий салат, веранда'
  return 'что-нибудь вкусное'
}

const TIME_CHIPS = [
  { label: 'Быстро', sub: '15–30 мин', icon: 'timer', value: '15 мин' },
  { label: 'Обычно', sub: '~45 мин', icon: 'restaurant', value: '30 мин' },
  { label: 'Не спеша', sub: '1+ час', icon: 'wine_bar', value: '60 мин' },
]

interface HomeProps {
  onSearch: (query: string, lat: number, lon: number) => void
  initialQuery?: string
  onQueryConsumed?: () => void
}

type LocationMode = 'auto' | 'home' | 'work' | 'manual'

function getTgLocationManager(): any {
  try { return (window as any).Telegram?.WebApp?.LocationManager } catch { return null }
}

export default function Home({ onSearch, initialQuery = '', onQueryConsumed }: HomeProps) {
  const [query, setQuery] = useState(initialQuery)
  const [timeChip, setTimeChip] = useState<string | null>(() => localStorage.getItem('fc_time_preference'))
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [locationMode, setLocationMode] = useState<LocationMode>('auto')
  const [manualAddress, setManualAddress] = useState('')
  const savedGeo = (() => { try { const r = localStorage.getItem('fc_geo_coords'); return r ? JSON.parse(r) as { lat: number; lon: number } : null } catch { return null } })()
  const [geoState, setGeoState] = useState<'idle' | 'loading' | 'granted' | 'error'>(savedGeo ? 'granted' : 'idle')
  const [geoCoords, setGeoCoords] = useState<{ lat: number; lon: number } | null>(savedGeo)
  const [geocoding, setGeocoding] = useState(false)
  const [geoError, setGeoError] = useState('')
  const [weather, setWeather] = useState<WeatherData | null>(null)
  const [weatherVisible, setWeatherVisible] = useState(false)

  useEffect(() => {
    getProfile().then(setProfile).catch(() => {})
    getWeather().then(w => {
      if (w) {
        setWeather(w)
        setTimeout(() => setWeatherVisible(true), 100)
      }
    }).catch(() => {})

    // Silently refresh GPS coordinates in background if we have cached ones
    if (savedGeo) {
      const lm = getTgLocationManager()
      if (lm) {
        const tryRefresh = () => {
          lm.getLocation((loc: any) => {
            if (loc) {
              const coords = { lat: loc.latitude, lon: loc.longitude }
              setGeoCoords(coords)
              try { localStorage.setItem('fc_geo_coords', JSON.stringify(coords)) } catch {}
            }
          })
        }
        if (lm.isInited) tryRefresh()
        else lm.init(() => tryRefresh())
      } else if (navigator.geolocation) {
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            const coords = { lat: pos.coords.latitude, lon: pos.coords.longitude }
            setGeoCoords(coords)
            try { localStorage.setItem('fc_geo_coords', JSON.stringify(coords)) } catch {}
          },
          () => {},
          { timeout: 10000 },
        )
      }
    }
  }, [])

  // Sync initialQuery when it changes (e.g., from history repeat)
  useEffect(() => {
    if (initialQuery) {
      setQuery(initialQuery)
      onQueryConsumed?.()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialQuery])

  const requestGeo = (onSuccess: (lat: number, lon: number) => void) => {
    setGeoState('loading')
    setGeoError('')
    const lm = getTgLocationManager()

    if (lm) {
      const tryGetLocation = () => {
        lm.getLocation((loc: any) => {
          if (loc) {
            setGeoState('granted')
            setGeoCoords({ lat: loc.latitude, lon: loc.longitude })
            try { localStorage.setItem('fc_geo_coords', JSON.stringify({ lat: loc.latitude, lon: loc.longitude })) } catch {}
            onSuccess(loc.latitude, loc.longitude)
          } else {
            setGeoState('error')
            setGeoError('Геолокация недоступна — укажи адрес вручную')
          }
        })
      }
      if (lm.isInited) tryGetLocation()
      else lm.init(() => tryGetLocation())
    } else if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        pos => {
          setGeoState('granted')
          setGeoCoords({ lat: pos.coords.latitude, lon: pos.coords.longitude })
          try { localStorage.setItem('fc_geo_coords', JSON.stringify({ lat: pos.coords.latitude, lon: pos.coords.longitude })) } catch {}
          onSuccess(pos.coords.latitude, pos.coords.longitude)
        },
        () => {
          setGeoState('error')
          setGeoError('Геолокация недоступна — укажи адрес вручную')
        },
        { timeout: 10000 },
      )
    } else {
      setGeoState('error')
      setGeoError('Геолокация не поддерживается')
    }
  }

  const buildQuery = () => {
    const parts: string[] = []
    if (query.trim()) parts.push(query.trim())
    if (timeChip) parts.push(timeChip)
    return parts.join(', ') || 'посоветуй что поесть'
  }

  const handleSubmit = async () => {
    const q = buildQuery()

    if (locationMode === 'home' && profile?.home_address) {
      if (profile.home_lat && profile.home_lon) {
        onSearch(q, profile.home_lat, profile.home_lon)
      } else {
        const result = await geocodeAddress(profile.home_address)
        if (result) onSearch(q, result.lat, result.lon)
        else setGeoError('Не удалось найти адрес дома')
      }
      return
    }

    if (locationMode === 'work' && profile?.work_address) {
      if (profile.work_lat && profile.work_lon) {
        onSearch(q, profile.work_lat, profile.work_lon)
      } else {
        const result = await geocodeAddress(profile.work_address)
        if (result) onSearch(q, result.lat, result.lon)
        else setGeoError('Не удалось найти адрес работы')
      }
      return
    }

    if (locationMode === 'manual') {
      if (!manualAddress.trim()) {
        setGeoError('Укажи адрес для поиска')
        return
      }
      setGeocoding(true)
      const result = await geocodeAddress(manualAddress.trim())
      setGeocoding(false)
      if (result) {
        setGeoError('')
        onSearch(q, result.lat, result.lon)
      } else {
        setGeoError('Адрес не найден. Попробуй уточнить.')
      }
      return
    }

    // auto (GPS)
    if (geoCoords) {
      onSearch(q, geoCoords.lat, geoCoords.lon)
    } else {
      requestGeo((lat, lon) => onSearch(q, lat, lon))
    }
  }

  const hasHome = !!profile?.home_address
  const hasWork = !!profile?.work_address

  return (
    <div className="min-h-screen bg-[#0e0e0e] pb-24">
      {/* Header */}
      <header className="fixed top-0 w-full z-50 bg-neutral-900/70 backdrop-blur-xl flex justify-between items-center px-6 h-16 border-b border-white/5">
        <span className="material-symbols-outlined text-[#cefc20]">restaurant_menu</span>
        <h1 className="font-['Manrope'] font-bold text-xl text-white uppercase tracking-wider">Food Concierge</h1>
        <span className="w-6" />
      </header>

      <main className="px-5 pt-24 space-y-7">
        {/* Weather hint */}
        {weather && (
          <button
            onClick={() => setQuery(getWeatherSearchQuery(weather.condition, weather.temperature))}
            className="transition-opacity duration-500 ease-in-out"
            style={{
              opacity: weatherVisible ? 1 : 0,
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '8px 16px',
              borderRadius: '9999px',
              background: 'rgba(206,252,32,0.1)',
              border: '1px solid rgba(206,252,32,0.2)',
              fontFamily: 'Inter, sans-serif',
              fontSize: '13px',
              color: '#ababab',
              cursor: 'pointer',
            }}
          >
            <span>{getWeatherEmoji(weather.condition, weather.temperature)}</span>
            <span>{weather.temperature > 0 ? '+' : ''}{Math.round(weather.temperature)}°</span>
            <span style={{ margin: '0 2px', opacity: 0.4 }}>—</span>
            <span>{getWeatherHint(weather.condition, weather.temperature)}</span>
          </button>
        )}

        {/* Hero */}
        <section>
          <div className="inline-block px-3 py-1 bg-[#cefc20]/10 rounded-full mb-2">
            <p className="font-['Manrope'] text-[10px] font-bold uppercase tracking-widest text-[#cefc20]">Персональный консьерж</p>
          </div>
          <h2 className="font-['Manrope'] text-4xl font-extrabold text-white leading-tight tracking-tight">
            Что нужно<br />сейчас?
          </h2>
        </section>

        {/* Location */}
        <section className="space-y-2.5">
          <p className="text-[11px] font-bold uppercase tracking-[0.1rem] text-[#ababab]">Где искать?</p>

          {/* GPS button */}
          <button
            onClick={() => {
              setLocationMode('auto')
              if (geoState !== 'granted') requestGeo(() => {})
            }}
            className={`w-full flex items-center gap-4 p-4 rounded-xl transition-all active:scale-[0.98] ${
              locationMode === 'auto' && geoState === 'granted'
                ? 'bg-[#cefc20]/10 border border-[#cefc20]/60'
                : 'bg-[#262626] border border-transparent hover:border-[#cefc20]/20'
            }`}
          >
            <div className={`w-10 h-10 rounded-lg flex items-center justify-center shrink-0 ${
              locationMode === 'auto' && geoState === 'granted'
                ? 'bg-[#cefc20] text-[#506500]'
                : 'bg-[#131313] text-[#ababab]'
            }`}>
              {geoState === 'loading' && locationMode === 'auto'
                ? <div className="animate-spin w-5 h-5 border-2 border-[#ababab] border-t-transparent rounded-full" />
                : <span className="material-symbols-outlined">my_location</span>
              }
            </div>
            <div className="flex-1 text-left">
              <p className={`font-semibold text-sm ${locationMode === 'auto' && geoState === 'granted' ? 'text-[#cefc20]' : 'text-white'}`}>
                {geoState === 'loading' && locationMode === 'auto' ? 'Определяю положение...' : 'Рядом со мной'}
              </p>
              <p className="text-xs text-[#ababab]">По GPS</p>
            </div>
            {locationMode === 'auto' && geoState === 'granted' && (
              <span className="material-symbols-outlined text-[#cefc20] ms-fill">check_circle</span>
            )}
          </button>

          {/* Home/Work */}
          {(hasHome || hasWork) && (
            <div className="flex gap-2">
              {hasHome && (
                <button
                  onClick={() => setLocationMode(locationMode === 'home' ? 'auto' : 'home')}
                  className={`flex-1 flex items-center justify-center gap-2 py-3 px-4 rounded-xl border transition-all active:scale-95 ${
                    locationMode === 'home'
                      ? 'bg-[#cefc20]/10 border-[#cefc20]/60 text-[#cefc20]'
                      : 'bg-[#262626] border-transparent text-[#ababab] hover:border-[#cefc20]/20'
                  }`}
                >
                  <span className={`material-symbols-outlined text-base ${locationMode === 'home' ? 'text-[#cefc20]' : 'text-[#ababab]'}`}>home</span>
                  <span className="text-sm font-medium">Дом</span>
                </button>
              )}
              {hasWork && (
                <button
                  onClick={() => setLocationMode(locationMode === 'work' ? 'auto' : 'work')}
                  className={`flex-1 flex items-center justify-center gap-2 py-3 px-4 rounded-xl border transition-all active:scale-95 ${
                    locationMode === 'work'
                      ? 'bg-[#cefc20]/10 border-[#cefc20]/60 text-[#cefc20]'
                      : 'bg-[#262626] border-transparent text-[#ababab] hover:border-[#cefc20]/20'
                  }`}
                >
                  <span className={`material-symbols-outlined text-base ${locationMode === 'work' ? 'text-[#cefc20]' : 'text-[#ababab]'}`}>work</span>
                  <span className="text-sm font-medium">Работа</span>
                </button>
              )}
            </div>
          )}

          {/* Manual address toggle */}
          <button
            onClick={() => setLocationMode(locationMode === 'manual' ? 'auto' : 'manual')}
            className={`w-full flex items-center gap-3 px-4 py-3 rounded-xl border text-sm transition-all ${
              locationMode === 'manual'
                ? 'bg-[#cefc20]/10 border-[#cefc20]/60 text-[#cefc20]'
                : 'bg-[#262626] border-transparent text-[#ababab] hover:border-[#cefc20]/20'
            }`}
          >
            <span className="material-symbols-outlined text-base">edit_location</span>
            <span className="font-medium">Указать адрес вручную</span>
          </button>

          {locationMode === 'manual' && (
            <input
              type="text"
              placeholder="Ваш адрес или место..."
              value={manualAddress}
              onChange={e => setManualAddress(e.target.value)}
              autoFocus
              className="w-full px-4 py-3 rounded-xl bg-[#262626] border border-transparent outline-none text-white placeholder:text-[#ababab] text-sm focus:border-[#cefc20]/40 transition-colors"
            />
          )}

          {geoError && (
            <div className="px-4 py-3 rounded-lg bg-red-900/30 border border-red-500/20 text-red-400 text-sm flex items-center gap-2">
              <span className="material-symbols-outlined text-base shrink-0">location_off</span>
              {geoError}
            </div>
          )}
        </section>

        {/* What do you want? */}
        <section>
          <label className="block text-[11px] font-bold uppercase tracking-[0.1rem] text-[#ababab] mb-3">Что хотите?</label>
          <textarea
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="Суши, паста, бургер... или кухня, настроение, ситуация"
            rows={3}
            className="w-full px-5 py-4 rounded-xl bg-[#262626] border-none outline-none text-white placeholder:text-[#ababab] focus:ring-1 focus:ring-[#cefc20]/40 transition-all resize-none leading-relaxed text-base"
          />
        </section>

        {/* Time */}
        <section>
          <label className="block text-[11px] font-bold uppercase tracking-[0.1rem] text-[#ababab] mb-3">Сколько времени?</label>
          <div className="grid grid-cols-3 gap-2">
            {TIME_CHIPS.map(chip => (
              <button
                key={chip.value}
                onClick={() => setTimeChip(timeChip === chip.value ? null : chip.value)}
                className={`flex flex-col items-center justify-center p-4 rounded-xl transition-all active:scale-95 ${
                  timeChip === chip.value
                    ? 'bg-[#262626] border border-[#cefc20]/60'
                    : 'bg-[#262626] border border-transparent hover:border-[#cefc20]/20'
                }`}
              >
                <span className={`material-symbols-outlined text-xl mb-1 ${timeChip === chip.value ? 'text-[#cefc20]' : 'text-[#ababab]'}`}>
                  {chip.icon}
                </span>
                <span className={`font-medium text-sm ${timeChip === chip.value ? 'text-white' : 'text-white'}`}>{chip.label}</span>
                <span className="text-[10px] text-[#ababab] mt-0.5">{chip.sub}</span>
              </button>
            ))}
          </div>
        </section>

        {/* CTA — primary action */}
        <button
          onClick={handleSubmit}
          disabled={geocoding}
          className="w-full h-14 rounded-full bg-[#cefc20] text-[#506500] font-['Manrope'] font-extrabold text-lg shadow-[0_20px_50px_rgba(206,252,32,0.15)] active:scale-95 transition-all duration-200 flex items-center justify-center gap-3 disabled:opacity-50"
        >
          {geocoding ? (
            <>
              <div className="animate-spin w-5 h-5 border-2 border-[#506500] border-t-transparent rounded-full" />
              Поиск адреса...
            </>
          ) : (
            <>
              <span>Найти варианты</span>
              <span className="material-symbols-outlined">arrow_forward</span>
            </>
          )}
        </button>

        {/* Quick scenario chips */}
        <section>
          <p className="text-[11px] font-bold uppercase tracking-[0.1rem] text-[#ababab] mb-3">Быстрый выбор</p>
          <div className="flex flex-wrap gap-2">
            {quickScenarios.map(label => (
              <button
                key={label}
                onClick={() => setQuery(label)}
                className="px-4 py-2 rounded-full text-sm font-medium bg-[#262626] text-[#ababab] border border-transparent hover:border-[#cefc20]/20 hover:text-[#cefc20] active:scale-95 transition-all"
              >
                {label}
              </button>
            ))}
          </div>
        </section>

        {/* Discovery bento grid */}
        <section>
          <p style={{ fontFamily: 'Manrope', fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '2px', color: '#ababab', marginBottom: 12 }}>
            Идеи
          </p>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            <button
              onClick={() => setQuery('бизнес-ланч до 700р')}
              style={{
                background: 'linear-gradient(135deg, #1a2a3a 0%, #162a2f 100%)',
                border: 'none',
                borderRadius: '1rem',
                padding: 16,
                textAlign: 'left' as const,
                cursor: 'pointer',
                transition: 'transform 0.2s',
              }}
              onMouseEnter={e => (e.currentTarget.style.transform = 'scale(1.02)')}
              onMouseLeave={e => (e.currentTarget.style.transform = 'scale(1)')}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 32, color: '#5bc0de', display: 'block', marginBottom: 8 }}>lunch_dining</span>
              <span style={{ fontFamily: 'Manrope', fontWeight: 700, fontSize: 15, color: '#fff', display: 'block' }}>Бизнес-ланч</span>
              <span style={{ fontFamily: 'Inter', fontSize: 12, color: '#ababab', display: 'block', marginTop: 2 }}>Быстро и недорого</span>
            </button>
            <button
              onClick={() => setQuery('романтический ужин')}
              style={{
                background: 'linear-gradient(135deg, #2a1a2e 0%, #301a2a 100%)',
                border: 'none',
                borderRadius: '1rem',
                padding: 16,
                textAlign: 'left' as const,
                cursor: 'pointer',
                transition: 'transform 0.2s',
              }}
              onMouseEnter={e => (e.currentTarget.style.transform = 'scale(1.02)')}
              onMouseLeave={e => (e.currentTarget.style.transform = 'scale(1)')}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 32, color: '#e07aae', display: 'block', marginBottom: 8 }}>favorite</span>
              <span style={{ fontFamily: 'Manrope', fontWeight: 700, fontSize: 15, color: '#fff', display: 'block' }}>Романтический ужин</span>
              <span style={{ fontFamily: 'Inter', fontSize: 12, color: '#ababab', display: 'block', marginTop: 2 }}>Особенная атмосфера</span>
            </button>
            <button
              onClick={() => setQuery('новые интересные места рядом')}
              style={{
                gridColumn: '1 / -1',
                background: 'linear-gradient(135deg, #1a2a1a 0%, #1f2e15 100%)',
                border: 'none',
                borderRadius: '1rem',
                padding: 16,
                textAlign: 'left' as const,
                cursor: 'pointer',
                transition: 'transform 0.2s',
                display: 'flex',
                alignItems: 'center',
                gap: 14,
              }}
              onMouseEnter={e => (e.currentTarget.style.transform = 'scale(1.02)')}
              onMouseLeave={e => (e.currentTarget.style.transform = 'scale(1)')}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 32, color: '#cefc20', flexShrink: 0 }}>explore</span>
              <div>
                <span style={{ fontFamily: 'Manrope', fontWeight: 700, fontSize: 15, color: '#fff', display: 'block' }}>Новые места</span>
                <span style={{ fontFamily: 'Inter', fontSize: 12, color: '#ababab', display: 'block', marginTop: 2 }}>Открыть для себя</span>
              </div>
            </button>
          </div>
        </section>

      </main>
    </div>
  )
}
