import { useNavigate, useLocation } from 'react-router-dom'
import { useState } from 'react'
import BottomNav from '../components/BottomNav'

export default function GeoPermission() {
  const navigate = useNavigate()
  const location = useLocation()
  const quickFlow = location.state?.quickFlow
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  function handleAllowGeo() {
    if (!navigator.geolocation) {
      setError('Геолокация не поддерживается вашим браузером')
      return
    }

    setLoading(true)
    setError(null)

    navigator.geolocation.getCurrentPosition(
      (position) => {
        const coords = {
          lat: position.coords.latitude,
          lon: position.coords.longitude,
        }
        localStorage.setItem('fc_location', JSON.stringify(coords))
        setLoading(false)
        navigate('/onboarding/time', quickFlow ? { state: { quickFlow: true } } : undefined)
      },
      (err) => {
        setLoading(false)
        const messages = {
          1: 'Доступ к геолокации запрещён. Разрешите в настройках браузера.',
          2: 'Не удалось определить местоположение. Попробуйте ещё раз.',
          3: 'Время ожидания истекло. Попробуйте ещё раз.',
        }
        setError(messages[err.code] || 'Не удалось получить геолокацию')
      },
      { enableHighAccuracy: true, timeout: 10000 }
    )
  }

  return (
    <div className="min-h-screen bg-surface pb-36">
      {/* Header */}
      <header className="flex items-center w-full px-6 py-4 sticky top-0 z-50 bg-surface shadow-[0_2px_8px_rgba(29,29,3,0.04)]">
        <button
          onClick={() => navigate('/welcome')}
          className="text-primary hover:opacity-80 transition-opacity active:scale-95"
        >
          <span className="material-symbols-outlined">arrow_back</span>
        </button>
        <h1 className="font-headline font-bold text-2xl tracking-tight text-primary mx-auto">
          Тур-де-Кафе
        </h1>
        {/* Spacer to center title */}
        <div className="w-10" />
      </header>

      <main className="px-6 pt-8 max-w-md mx-auto flex flex-col items-center">
        {/* Hero area */}
        <div className="w-full rounded-[1rem] bg-gradient-to-br from-primary-fixed to-secondary-fixed flex items-center justify-center py-16 mb-8">
          <span className="material-symbols-outlined text-on-primary-fixed text-[80px] opacity-60">
            local_cafe
          </span>
        </div>

        {/* Main card */}
        <div className="w-full bg-surface-container rounded-[1rem] p-8 shadow-[0_4px_24px_rgba(29,29,3,0.06)]">
          <h2 className="font-headline text-2xl font-bold text-on-surface text-center mb-2">
            Показывать места рядом с вами?
          </h2>
          <p className="text-on-surface-variant text-center text-sm mb-8">
            Геолокация поможет найти лучшие заведения поблизости
          </p>

          {/* Error toast */}
          {error && (
            <div className="bg-error-container text-on-error-container rounded-[1rem] px-4 py-3 text-sm mb-6 text-center">
              {error}
            </div>
          )}

          {/* CTA button */}
          <button
            onClick={handleAllowGeo}
            disabled={loading}
            className="w-full bg-gradient-to-r from-primary to-primary-container text-on-primary font-semibold py-4 rounded-full active:scale-95 transition-transform disabled:opacity-60"
          >
            {loading ? 'Определяем...' : 'Разрешить геолокацию'}
          </button>

          {/* Skip link */}
          <button
            onClick={() => navigate('/onboarding/time', quickFlow ? { state: { quickFlow: true } } : undefined)}
            className="w-full text-primary text-sm font-medium mt-4 py-2 hover:opacity-80 transition-opacity active:scale-95"
          >
            Указать район вручную
          </button>
        </div>
      </main>

      <BottomNav />
    </div>
  )
}
