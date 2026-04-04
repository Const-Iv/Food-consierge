import { useNavigate } from 'react-router-dom'
import { useEffect } from 'react'

export default function Welcome() {
  const navigate = useNavigate()

  useEffect(() => {
    if (localStorage.getItem('fc_onboarded')) {
      navigate('/', { replace: true })
    }
  }, [navigate])

  function handleNavigate(path) {
    localStorage.setItem('fc_welcomed', 'true')
    navigate(path)
  }

  return (
    <div className="min-h-screen bg-surface flex flex-col">
      {/* Top bar */}
      <header className="px-6 py-4">
        <h1 className="font-headline font-bold text-2xl tracking-tight text-primary text-center">
          Тур-де-Кафе
        </h1>
      </header>

      {/* Hero with dark gradient simulating restaurant ambiance */}
      <div className="relative flex-1 flex flex-col justify-end mx-4 mb-6 rounded-[1rem] overflow-hidden shadow-[0_8px_32px_rgba(29,29,3,0.04)]">
        {/* Dark restaurant background gradient */}
        <div className="absolute inset-0 bg-gradient-to-b from-[#1a0e08] via-[#2d1810] to-[#1a0e08]" />
        {/* Warm ambient glow */}
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_50%_30%,rgba(159,64,45,0.3),transparent_70%)]" />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_80%_60%,rgba(121,89,0,0.15),transparent_50%)]" />

        {/* Glass panel overlay */}
        <div className="relative mt-auto m-4 p-6 rounded-[1rem] bg-[#fefccf]/80 backdrop-blur-xl">
          <h2 className="font-headline text-2xl font-bold text-on-background leading-tight mb-3">
            Поможем быстро выбрать, где поесть сейчас.
          </h2>
          <p className="text-on-surface-variant text-sm leading-relaxed mb-6">
            Ваш персональный консьерж найдёт идеальное место за мгновение
          </p>

          {/* CTA buttons */}
          <div className="flex flex-col gap-3">
            <button
              onClick={() => handleNavigate('/')}
              className="w-full py-3.5 rounded-full bg-gradient-to-r from-primary to-primary-container text-on-primary font-semibold text-base shadow-md active:scale-95 transition-transform"
            >
              <span className="flex flex-col items-center">
                <span className="flex items-center gap-2 font-bold">
                  <span className="material-symbols-outlined text-[20px]">restaurant_menu</span>
                  Выбрать сейчас
                </span>
                <span className="text-xs text-on-primary/70 mt-0.5">Быстрый запрос без регистрации</span>
              </span>
            </button>
            <button
              onClick={() => handleNavigate('/onboarding/geo')}
              className="w-full py-3.5 rounded-full border-2 border-primary text-primary font-semibold text-base active:scale-95 transition-transform"
            >
              <span className="flex flex-col items-center">
                <span className="flex items-center gap-2 font-bold">
                  <span className="material-symbols-outlined text-[20px]">settings_heart</span>
                  Настроить точнее
                </span>
                <span className="text-xs text-on-surface-variant/70 mt-0.5">Сохранить профиль для точных рекомендаций</span>
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
