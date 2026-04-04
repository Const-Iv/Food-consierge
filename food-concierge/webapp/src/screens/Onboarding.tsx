import { useState, useEffect } from 'react'
import { authPhone, updateProfile, parseProfileText } from '../api/client'
import type { ParsedProfile } from '../api/client'

const AI_SUGGESTION_TAGS = [
  'Вегетарианец', 'Веган', 'Без глютена', 'Без лактозы',
  'Не ем острое', 'Люблю суши', 'Итальянская кухня', 'Грузинская кухня',
  'Без орехов', 'Халяль', 'Люблю завтраки', 'Морепродукты',
]

const VALUE_PROPS = [
  { icon: 'psychology', title: 'Память о вас', desc: 'Не придётся вводить одно и то же' },
  { icon: 'target', title: 'Точные рекомендации', desc: 'Подбор с учётом ваших предпочтений' },
  { icon: 'speed', title: 'Быстрее результат', desc: 'Меньше вопросов — больше ответов' },
]

const CONSENT_ITEMS = [
  { id: 'terms', label: 'Принимаю пользовательское соглашение', tag: 'обязательно', required: true, desc: 'Мы используем их, чтобы сделать ваш опыт лучше и безопаснее.' },
  { id: 'data', label: 'Соглашаюсь на обработку персональных данных', tag: 'обязательно', required: true, desc: 'Что мы сохраняем: аллергии, пожелания, любимые заведения.' },
  { id: 'food', label: 'Разрешаю учитывать пожелания и ограничения', tag: 'рекомендуется', required: false, desc: 'Это позволит подбирать точнее.' },
  { id: 'marketing', label: 'Получать рекомендации и обновления', tag: 'по желанию', required: false, desc: 'Необязательно, но полезно.' },
] as const

type Step = 'welcome' | 'geo' | 'time' | 'phone' | 'consents' | 'ai-input' | 'profile-review'

// Quick flow: welcome → geo → time → done (3 steps)
// Full flow:  welcome → phone → consents → ai-input → profile-review (5 steps)
const QUICK_STEPS: Step[] = ['welcome', 'geo', 'time']
const FULL_STEPS: Step[] = ['welcome', 'phone', 'consents', 'ai-input', 'profile-review']

interface Props {
  onComplete: () => void
  skipPhone?: boolean
}

function getTgWebApp(): any {
  try { return (window as any).Telegram?.WebApp } catch { return null }
}

function StepIndicator({ step, flow }: { step: Step; flow: 'quick' | 'full' }) {
  const steps = flow === 'quick' ? QUICK_STEPS : FULL_STEPS
  const idx = steps.indexOf(step)
  const total = steps.length
  if (idx < 0) return null
  return (
    <div className="flex items-center gap-1.5 mb-6">
      {steps.map((_, i) => (
        <div
          key={i}
          className={`h-1 rounded-full transition-all ${
            i === idx ? 'w-8 bg-[#cefc20]' : i < idx ? 'w-5 bg-[#cefc20]/40' : 'w-5 bg-[#262626]'
          }`}
        />
      ))}
      <span className="ml-2 text-[10px] uppercase tracking-widest text-[#ababab] font-semibold">
        {idx + 1} из {total}
      </span>
    </div>
  )
}

function getTgLocationManager(): any {
  try { return (window as any).Telegram?.WebApp?.LocationManager } catch { return null }
}

export default function Onboarding({ onComplete, skipPhone = false }: Props) {
  // skipPhone=true means user already authorized → skip welcome, go straight to profile setup
  const [step, setStep] = useState<Step>(skipPhone ? 'consents' : 'welcome')
  const [flow, setFlow] = useState<'quick' | 'full'>(skipPhone ? 'full' : 'quick')
  const [phoneLoading, setPhoneLoading] = useState(false)
  const [phoneError, setPhoneError] = useState('')
  const [manualPhone, setManualPhone] = useState('')
  const [showManual, setShowManual] = useState(false)

  // Geo state
  const [geoState, setGeoState] = useState<'idle' | 'loading' | 'granted' | 'error'>('idle')
  const [geoError, setGeoError] = useState('')
  // Time state
  const [timeChoice, setTimeChoice] = useState<string | null>(null)

  const [consents, setConsents] = useState<Record<string, boolean>>({
    terms: true, data: true, food: true, marketing: false,
  })
  const [consentSaving, setConsentSaving] = useState(false)

  const [aiInput, setAiInput] = useState('')
  const [parsing, setParsing] = useState(false)
  const [parsedProfile, setParsedProfile] = useState<ParsedProfile | null>(null)
  const [profileSaving, setProfileSaving] = useState(false)

  const toggleConsent = (id: string) => setConsents(prev => ({ ...prev, [id]: !prev[id] }))

  const handleRequestPhone = () => {
    const tg = getTgWebApp()
    if (tg?.requestContact) {
      setPhoneLoading(true)
      const handler = async (data: any) => {
        tg.offEvent('contactRequested', handler)
        setPhoneLoading(false)
        if (data?.status === 'sent') {
          const phone = data?.response?.contact?.phone_number
          const tgId = tg.initDataUnsafe?.user?.id?.toString() ?? '0'
          if (phone) {
            try {
              await authPhone(phone, tgId)
              setStep('consents')
            } catch {
              setPhoneError('Ошибка регистрации. Попробуй ещё раз.')
            }
          } else {
            setPhoneError('Не удалось получить номер. Введи вручную.')
            setShowManual(true)
          }
        } else {
          setPhoneError('Телефон не передан. Введи вручную.')
          setShowManual(true)
        }
      }
      tg.onEvent('contactRequested', handler)
      tg.requestContact()
    } else {
      setShowManual(true)
    }
  }

  const handleManualPhone = async () => {
    if (!manualPhone.trim()) return
    setPhoneLoading(true)
    try {
      const tg = getTgWebApp()
      const tgId = tg?.initDataUnsafe?.user?.id?.toString() ?? '0'
      await authPhone(manualPhone.trim(), tgId)
      setStep('consents')
    } catch {
      setPhoneError('Ошибка. Проверь номер и попробуй ещё раз.')
    }
    setPhoneLoading(false)
  }

  const finishAsGuest = async () => {
    try {
      const tg = getTgWebApp()
      const tgId = tg?.initDataUnsafe?.user?.id?.toString() ?? '0'
      if (tgId !== '0') await authPhone(`tg_${tgId}`, tgId)
      await updateProfile({ is_guest: 1, onboarding_done: 1 })
    } catch { /* best-effort */ }
    onComplete()
  }

  const handleQuickStart = () => {
    setFlow('quick')
    setStep('geo')
  }

  const handleStartFull = () => {
    setFlow('full')
    if (skipPhone) {
      setStep('consents')
    } else {
      setStep('phone')
    }
  }

  const requestGeo = () => {
    setGeoState('loading')
    setGeoError('')

    const lm = getTgLocationManager()
    if (lm) {
      const tryGet = () => {
        lm.getLocation((loc: any) => {
          if (loc) {
            try { localStorage.setItem('fc_geo_coords', JSON.stringify({ lat: loc.latitude, lon: loc.longitude })) } catch {}
            setGeoState('granted')
          } else {
            setGeoState('error')
            setGeoError('Геолокация недоступна')
          }
        })
      }
      if (lm.isInited) tryGet()
      else lm.init(() => tryGet())
    } else if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          try { localStorage.setItem('fc_geo_coords', JSON.stringify({ lat: pos.coords.latitude, lon: pos.coords.longitude })) } catch {}
          setGeoState('granted')
        },
        () => { setGeoState('error'); setGeoError('Геолокация недоступна — укажите адрес на экране поиска') },
        { timeout: 10000 },
      )
    } else {
      setGeoState('error')
      setGeoError('Геолокация не поддерживается')
    }
  }

  const handleGeoNext = () => {
    setStep('time')
  }

  const handleTimeNext = () => {
    if (timeChoice) {
      try { localStorage.setItem('fc_time_preference', timeChoice) } catch {}
    }
    finishAsGuest()
  }

  const handleConsents = async () => {
    setConsentSaving(true)
    try {
      await updateProfile({
        consent_terms: consents.terms ? 1 : 0,
        consent_data: consents.data ? 1 : 0,
        consent_food_prefs: consents.food ? 1 : 0,
        consent_marketing: consents.marketing ? 1 : 0,
      })
    } catch { /* best-effort */ }
    setStep('ai-input')
    setConsentSaving(false)
  }

  const handleAiInputSubmit = async (skip = false) => {
    if (!skip && aiInput.trim()) {
      setParsing(true)
      try {
        const parsed = await parseProfileText(aiInput)
        setParsedProfile(parsed)
        await updateProfile({ profile_notes: aiInput })
      } catch { /* best-effort */ }
      setParsing(false)
    }
    setStep('profile-review')
  }

  const handleProfileComplete = async () => {
    setProfileSaving(true)
    try {
      if (parsedProfile) {
        await updateProfile({
          preferred_cuisines: parsedProfile.cuisines.length > 0 ? parsedProfile.cuisines : undefined,
          restrictions: parsedProfile.restrictions.length > 0 ? parsedProfile.restrictions : undefined,
          home_address: parsedProfile.home_address || undefined,
          work_address: parsedProfile.work_address || undefined,
          onboarding_done: 1,
          is_guest: 0,
        })
      } else {
        await updateProfile({ onboarding_done: 1, is_guest: 0 })
      }
    } catch { /* best-effort */ }
    setProfileSaving(false)
    onComplete()
  }

  // Auto-trigger phone request when entering phone step in Telegram
  useEffect(() => {
    if (step !== 'phone') return
    const tg = getTgWebApp()
    if (tg?.requestContact) {
      handleRequestPhone()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step])

  // ── Welcome step ──
  if (step === 'welcome') {
    return (
      <div className="relative min-h-screen bg-[#0e0e0e] flex flex-col justify-center overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_50%_0%,rgba(206,252,32,0.04)_0%,transparent_70%)] pointer-events-none" />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_80%_60%,rgba(121,89,0,0.08),transparent_50%)] pointer-events-none" />

        <header className="absolute top-0 w-full flex justify-center items-center px-6 h-20">
          <div className="flex items-center gap-3 px-5 py-2 rounded-full border border-white/10 bg-[#131313]/60 backdrop-blur-md">
            <span className="material-symbols-outlined text-[#cefc20] text-xl">restaurant_menu</span>
            <span className="font-['Manrope'] text-lg font-bold text-white">Food Concierge</span>
          </div>
        </header>

        <main className="relative z-10 px-5 py-24 w-full max-w-sm mx-auto">
          <div className="glass-panel p-8 rounded-2xl shadow-2xl">
            <div className="space-y-4 mb-8 text-center">
              <h2 className="font-['Manrope'] text-3xl font-bold text-white leading-tight">
                Поможем быстро выбрать, где поесть.
              </h2>
              <p className="text-[#ababab] text-base leading-relaxed">
                Сохраним профиль — рекомендации станут точнее.
              </p>
            </div>

            {/* Value props */}
            <div className="grid grid-cols-2 gap-2 mb-8">
              {VALUE_PROPS.map((prop, i) => (
                <div
                  key={prop.icon}
                  className={`rounded-xl bg-white/5 border border-white/5 p-3 ${i === 2 ? 'col-span-2' : ''}`}
                >
                  <span className="material-symbols-outlined text-[#cefc20] text-xl mb-1 block">{prop.icon}</span>
                  <p className="text-white text-xs font-semibold">{prop.title}</p>
                  <p className="text-[#ababab] text-[10px] mt-0.5">{prop.desc}</p>
                </div>
              ))}
            </div>

            <div className="flex flex-col gap-4">
              <button
                onClick={handleStartFull}
                className="flex items-center justify-between p-5 rounded-xl bg-gradient-to-b from-[#1a1a1a] to-[#131313] border border-[#cefc20]/30 text-[#cefc20] font-bold text-lg shadow-lg active:scale-[0.98] transition-all"
              >
                <div className="flex flex-col items-start text-left">
                  <span className="text-lg font-bold">Настроить точнее</span>
                  <span className="text-xs font-normal text-[#cefc20]/60">Сохранить профиль для точных рекомендаций</span>
                </div>
                <span className="material-symbols-outlined text-3xl">settings_heart</span>
              </button>

              <button
                onClick={handleQuickStart}
                className="flex items-center justify-between p-5 rounded-xl border border-white/10 bg-white/5 text-white font-bold text-lg active:scale-[0.98] transition-all"
              >
                <div className="flex flex-col items-start text-left">
                  <span className="text-lg font-bold">Попробовать сейчас</span>
                  <span className="text-xs font-normal text-[#ababab]">Быстрый запрос без регистрации</span>
                </div>
                <span className="material-symbols-outlined text-3xl text-[#ababab]">arrow_forward</span>
              </button>
            </div>
          </div>
        </main>
      </div>
    )
  }

  // ── Geo Permission step (quick flow) ──
  if (step === 'geo') {
    return (
      <div className="min-h-screen bg-[#0e0e0e] flex flex-col">
        <header className="sticky top-0 z-50 bg-neutral-900/70 backdrop-blur-xl flex justify-between items-center px-6 h-16 border-b border-white/5">
          <button onClick={() => setStep('welcome')} className="p-1 text-[#ababab] hover:text-[#cefc20] transition-colors">
            <span className="material-symbols-outlined">arrow_back</span>
          </button>
          <h1 className="font-['Manrope'] font-bold text-xl text-white uppercase tracking-wider">Food Concierge</h1>
          <div className="w-6" />
        </header>

        <main className="flex-1 flex flex-col items-center justify-center px-5 pb-24">
          <StepIndicator step="geo" flow={flow} />

          <div className="w-full max-w-sm text-center space-y-6">
            <div className="w-20 h-20 rounded-full bg-[#cefc20]/10 flex items-center justify-center mx-auto">
              <span className="material-symbols-outlined text-[#cefc20] text-4xl">my_location</span>
            </div>

            <h2 className="font-['Manrope'] text-3xl font-bold text-white leading-tight">
              Показывать места рядом с вами?
            </h2>
            <p className="text-[#ababab] text-base leading-relaxed">
              Это нужно, чтобы искать заведения рядом и считать время до них.
            </p>

            {geoError && (
              <div className="px-4 py-3 rounded-xl bg-red-900/20 border border-red-500/20 text-red-400 text-sm">
                {geoError}
              </div>
            )}

            <button
              onClick={requestGeo}
              disabled={geoState === 'loading'}
              className="w-full py-5 bg-[#cefc20] text-[#506500] rounded-full font-bold text-lg shadow-[0_8px_32px_rgba(206,252,32,0.15)] active:scale-95 transition-all disabled:opacity-50 flex items-center justify-center gap-2 uppercase tracking-widest text-sm"
            >
              {geoState === 'loading' ? (
                <><div className="animate-spin w-5 h-5 border-2 border-[#506500] border-t-transparent rounded-full" /> Определяю...</>
              ) : geoState === 'granted' ? (
                <><span className="material-symbols-outlined text-lg">check_circle</span> Геолокация определена</>
              ) : 'Разрешить геолокацию'}
            </button>

            <button
              onClick={handleGeoNext}
              className="w-full py-2 text-[#ababab] font-medium text-sm hover:text-[#cefc20] transition-colors"
            >
              {geoState === 'granted' ? 'Продолжить' : 'Указать адрес вручную'}
            </button>
          </div>
        </main>
      </div>
    )
  }

  // ── Time Selection step (quick flow) ──
  if (step === 'time') {
    return (
      <div className="min-h-screen bg-[#0e0e0e] flex flex-col">
        <header className="sticky top-0 z-50 bg-neutral-900/70 backdrop-blur-xl flex justify-between items-center px-6 h-16 border-b border-white/5">
          <button onClick={() => setStep('geo')} className="p-1 text-[#ababab] hover:text-[#cefc20] transition-colors">
            <span className="material-symbols-outlined">arrow_back</span>
          </button>
          <h1 className="font-['Manrope'] font-bold text-xl text-white uppercase tracking-wider">Food Concierge</h1>
          <div className="w-6" />
        </header>

        <main className="flex-1 px-5 pt-8 pb-24">
          <StepIndicator step="time" flow={flow} />

          <div className="max-w-sm mx-auto text-center mb-10">
            <h2 className="font-['Manrope'] text-3xl font-bold text-white leading-tight mb-3">
              Сколько у вас времени?
            </h2>
            <p className="text-[#ababab] text-base">
              Мы подберём места, где вы точно успеете поесть.
            </p>
          </div>

          <div className="max-w-sm mx-auto space-y-4">
            <button
              onClick={() => setTimeChoice('45')}
              className={`w-full p-6 rounded-xl text-left transition-all active:scale-[0.98] ${
                timeChoice === '45'
                  ? 'bg-[#262626] border-2 border-[#cefc20]/60'
                  : 'bg-[#262626] border-2 border-transparent hover:border-[#cefc20]/20'
              }`}
            >
              <div className="flex items-center justify-between mb-2">
                <span className={`font-['Manrope'] font-bold text-4xl ${timeChoice === '45' ? 'text-[#cefc20]' : 'text-white'}`}>45 мин</span>
                <span className="material-symbols-outlined text-[#ababab] text-3xl">schedule</span>
              </div>
              <span className="font-semibold text-lg text-white block">Быстрый перекус</span>
              <span className="text-sm text-[#ababab]">Идеально для тех, кто спешит</span>
            </button>

            <button
              onClick={() => setTimeChoice('60+')}
              className={`w-full p-6 rounded-xl text-left transition-all active:scale-[0.98] ${
                timeChoice === '60+'
                  ? 'bg-[#262626] border-2 border-[#cefc20]/60'
                  : 'bg-[#262626] border-2 border-transparent hover:border-[#cefc20]/20'
              }`}
            >
              <div className="flex items-center justify-between mb-2">
                <span className={`font-['Manrope'] font-bold text-4xl ${timeChoice === '60+' ? 'text-[#cefc20]' : 'text-white'}`}>60+ мин</span>
                <span className="material-symbols-outlined text-[#ababab] text-3xl">restaurant</span>
              </div>
              <span className="font-semibold text-lg text-white block">Спокойный обед</span>
              <span className="text-sm text-[#ababab]">Для полноценного отдыха и вкуса</span>
            </button>
          </div>
        </main>

        <footer className="fixed bottom-0 left-0 right-0 px-5 pb-8 pt-4 bg-gradient-to-t from-[#0e0e0e] via-[#0e0e0e]/95 to-transparent">
          <button
            onClick={handleTimeNext}
            disabled={!timeChoice}
            className="w-full py-5 bg-[#cefc20] text-[#506500] rounded-full font-bold text-lg shadow-[0_8px_32px_rgba(206,252,32,0.15)] active:scale-95 transition-all disabled:opacity-40 flex items-center justify-center gap-2"
          >
            Показать варианты
            <span className="material-symbols-outlined">chevron_right</span>
          </button>
        </footer>
      </div>
    )
  }

  // ── Phone step ──
  if (step === 'phone') {
    return (
      <div className="relative min-h-screen bg-[#0e0e0e] flex flex-col justify-center overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_50%_0%,rgba(206,252,32,0.04)_0%,transparent_70%)] pointer-events-none" />

        <header className="absolute top-0 w-full z-50 flex justify-between items-center px-6 h-16 bg-neutral-900/70 backdrop-blur-xl border-b border-white/5">
          <button onClick={() => setStep('welcome')} className="p-1 text-[#ababab] hover:text-[#cefc20] transition-colors">
            <span className="material-symbols-outlined">arrow_back</span>
          </button>
          <h1 className="font-['Manrope'] font-bold text-xl text-white uppercase tracking-wider">Food Concierge</h1>
          <div className="w-6" />
        </header>

        <main className="relative z-10 px-5 py-24 w-full max-w-sm mx-auto">
          <StepIndicator step="phone" flow={flow} />

          <div className="glass-panel p-8 rounded-2xl shadow-2xl">
            <div className="space-y-4 mb-8 text-center">
              <h2 className="font-['Manrope'] text-3xl font-bold text-white leading-tight">
                Войти через Telegram
              </h2>
              <p className="text-[#ababab] text-base leading-relaxed">
                Сохраним профиль — рекомендации станут точнее.
              </p>
            </div>

            <div className="flex flex-col gap-4">
              {!showManual ? (
                <button
                  onClick={handleRequestPhone}
                  disabled={phoneLoading}
                  className="flex items-center justify-between p-5 rounded-xl bg-gradient-to-b from-[#1a1a1a] to-[#131313] border border-[#cefc20]/30 text-[#cefc20] font-bold text-lg shadow-lg active:scale-[0.98] transition-all disabled:opacity-50"
                >
                  <div className="flex flex-col items-start text-left">
                    <span className="text-lg font-bold">
                      {phoneLoading ? 'Ожидание...' : 'Поделиться номером'}
                    </span>
                    <span className="text-xs font-normal text-[#cefc20]/60">Через Telegram</span>
                  </div>
                  <span className="material-symbols-outlined text-3xl">smartphone</span>
                </button>
              ) : (
                <div className="space-y-3">
                  <input
                    type="tel"
                    placeholder="+7 900 123 45 67"
                    value={manualPhone}
                    onChange={e => setManualPhone(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && handleManualPhone()}
                    className="w-full py-4 px-5 rounded-xl bg-[#262626] border border-[#262626] outline-none text-white text-lg placeholder:text-[#ababab] focus:border-[#cefc20]/30 transition-colors"
                  />
                  <button
                    onClick={handleManualPhone}
                    disabled={phoneLoading}
                    className="w-full py-4 bg-[#cefc20] text-[#506500] rounded-full font-bold disabled:opacity-50"
                  >
                    {phoneLoading ? 'Сохраняю...' : 'Продолжить'}
                  </button>
                </div>
              )}
            </div>

            {phoneError && (
              <div className="mt-4 px-4 py-3 rounded-lg bg-red-900/30 border border-red-500/20 text-red-400 text-sm">
                {phoneError}
              </div>
            )}

            {!showManual && (
              <button
                onClick={() => setShowManual(true)}
                className="w-full mt-4 text-sm text-[#ababab] hover:text-[#ababab] transition-colors text-center"
              >
                Ввести номер вручную
              </button>
            )}
          </div>
        </main>
      </div>
    )
  }

  // ── Consents step ──
  if (step === 'consents') {
    const requiredMet = CONSENT_ITEMS.filter(c => c.required).every(c => consents[c.id])
    return (
      <div className="min-h-screen bg-[#0e0e0e] flex flex-col">
        <header className="sticky top-0 z-50 bg-neutral-900/70 backdrop-blur-xl flex justify-between items-center px-6 h-16 border-b border-white/5">
          <button onClick={() => setStep(skipPhone ? 'welcome' : 'phone')} className="p-1 text-[#ababab] hover:text-[#cefc20] transition-colors">
            <span className="material-symbols-outlined">arrow_back</span>
          </button>
          <h1 className="font-['Manrope'] font-bold text-xl text-white uppercase tracking-wider">Food Concierge</h1>
          <div className="w-6" />
        </header>
        <div className="px-5 pt-6 pb-24">
        <StepIndicator step="consents" flow={flow} />
        <div className="mb-8">
          <h2 className="font-['Manrope'] text-3xl font-bold text-white mb-2">
            Ваши согласия
          </h2>
          <p className="text-[#ababab] text-sm">Ваша безопасность — наш приоритет.</p>
        </div>

        <div className="space-y-3 mb-8">
          {CONSENT_ITEMS.map(item => (
            <div
              key={item.id}
              onClick={() => toggleConsent(item.id)}
              className={`flex items-start gap-4 p-4 rounded-xl cursor-pointer transition-colors ${
                consents[item.id] ? 'bg-[#cefc20]/10 border border-[#cefc20]/20' : 'bg-[#262626] border border-transparent'
              }`}
            >
              <div
                className={`mt-0.5 w-6 h-6 rounded-full border-2 flex items-center justify-center shrink-0 transition-colors ${
                  consents[item.id] ? 'bg-[#cefc20] border-[#cefc20]' : 'border-[#ababab]/30'
                }`}
              >
                {consents[item.id] && <span className="material-symbols-outlined text-[#506500] text-sm">check</span>}
              </div>
              <div className="flex-1 min-w-0">
                <span className="text-sm text-white leading-snug block">{item.label}</span>
                <span className={`text-[10px] mt-0.5 block ${item.required ? 'text-red-400' : 'text-[#ababab]'}`}>
                  ({item.tag})
                </span>
                <span className="text-xs text-[#ababab]/70 mt-1 block">{item.desc}</span>
              </div>
            </div>
          ))}
        </div>

        <button
          onClick={handleConsents}
          disabled={!requiredMet || consentSaving}
          className="w-full py-5 bg-[#cefc20] text-[#506500] rounded-full font-bold text-lg shadow-[0_8px_32px_rgba(206,252,32,0.1)] active:scale-[0.98] transition-all disabled:opacity-40"
        >
          {consentSaving ? 'Сохраняю...' : 'Продолжить'}
        </button>
        </div>
      </div>
    )
  }

  // ── AI Input step ──
  if (step === 'ai-input') {
    const addTag = (tag: string) => {
      setAiInput(prev => prev.trim() ? `${prev.trim()}, ${tag}` : tag)
    }

    return (
      <div className="min-h-screen bg-[#0e0e0e] flex flex-col">
        <header className="sticky top-0 z-50 bg-neutral-900/70 backdrop-blur-xl flex justify-between items-center px-6 h-16 border-b border-white/5">
          <button onClick={() => setStep('consents')} className="p-1 text-[#ababab] hover:text-[#cefc20] transition-colors">
            <span className="material-symbols-outlined">arrow_back</span>
          </button>
          <h1 className="font-['Manrope'] font-bold text-xl text-white uppercase tracking-wider">Food Concierge</h1>
          <div className="w-6" />
        </header>
        <div className="px-5 pt-6 pb-40">
        <StepIndicator step="ai-input" flow={flow} />

        <section className="mb-8">
          <p className="text-[10px] uppercase tracking-widest text-[#cefc20] mb-2">Ваши предпочтения</p>
          <h1 className="font-['Manrope'] text-3xl text-white font-bold leading-tight mb-3">
            Что вы хотите,<br />чтобы я запомнил?
          </h1>
          <p className="text-[#ababab] text-sm leading-relaxed">
            Расскажите своими словами — я разберусь.
          </p>
        </section>

        <div className="space-y-6">
          <textarea
            value={aiInput}
            onChange={e => setAiInput(e.target.value)}
            placeholder="Я вегетарианец, люблю японскую кухню. Не ем острое. Работаю в центре города..."
            rows={5}
            className="w-full py-4 px-4 rounded-xl bg-[#262626] border border-transparent outline-none text-white placeholder:text-[#ababab] focus:border-[#cefc20]/30 transition-colors resize-none leading-relaxed"
          />

          <div>
            <p className="text-[10px] uppercase tracking-widest text-[#ababab] font-semibold mb-3">Быстро добавить</p>
            <div className="flex flex-wrap gap-2">
              {AI_SUGGESTION_TAGS.map(tag => (
                <button
                  key={tag}
                  onClick={() => addTag(tag)}
                  className="px-3 py-1.5 rounded-lg bg-[#262626] border border-transparent text-[#ababab] text-sm hover:border-[#cefc20]/30 hover:text-[#cefc20] active:scale-95 transition-all"
                >
                  + {tag}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="fixed bottom-0 left-0 right-0 px-5 pb-8 pt-4 bg-gradient-to-t from-[#0e0e0e] via-[#0e0e0e]/95 to-transparent flex flex-col gap-3">
          <button
            onClick={() => handleAiInputSubmit(false)}
            disabled={parsing}
            className="w-full py-5 bg-[#cefc20] text-[#506500] rounded-full font-bold text-lg shadow-[0_8px_32px_rgba(206,252,32,0.1)] active:scale-[0.98] transition-all disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {parsing ? (
              <>
                <div className="animate-spin w-5 h-5 border-2 border-[#506500] border-t-transparent rounded-full" />
                Запоминаю...
              </>
            ) : 'Продолжить'}
          </button>
          <button
            onClick={() => handleAiInputSubmit(true)}
            className="w-full py-2 text-[#ababab] font-medium text-sm hover:text-[#ababab] transition-colors"
          >
            Пропустить
          </button>
        </div>
        </div>
      </div>
    )
  }

  // ── Profile Review step ──
  return (
    <div className="min-h-screen bg-[#0e0e0e] flex flex-col">
      <header className="sticky top-0 z-50 bg-neutral-900/70 backdrop-blur-xl flex justify-between items-center px-6 h-16 border-b border-white/5">
        <button onClick={() => setStep('ai-input')} className="p-1 text-[#ababab] hover:text-[#cefc20] transition-colors">
          <span className="material-symbols-outlined">arrow_back</span>
        </button>
        <h1 className="font-['Manrope'] font-bold text-xl text-white uppercase tracking-wider">Food Concierge</h1>
        <div className="w-6" />
      </header>
      <div className="px-5 pt-6 pb-40">
      <StepIndicator step="profile-review" flow={flow} />

      <section className="mb-8">
        <p className="text-[10px] uppercase tracking-widest text-[#cefc20] mb-2">Готово</p>
        <h1 className="font-['Manrope'] text-3xl text-white font-bold leading-tight mb-3">
          Вот что я<br />запомнил о вас
        </h1>
        {!parsedProfile && (
          <p className="text-[#ababab] text-sm leading-relaxed">
            Профиль пустой — можно заполнить позже в разделе «Профиль».
          </p>
        )}
      </section>

      {parsedProfile && (
        <div className="space-y-4 mb-8">
          {parsedProfile.restrictions.length > 0 && (
            <div className="bg-[#262626] rounded-xl p-4">
              <p className="text-[10px] uppercase tracking-widest text-[#ababab] font-semibold mb-3">Ограничения</p>
              <div className="flex flex-wrap gap-2">
                {parsedProfile.restrictions.map(r => (
                  <span key={r} className="px-3 py-1.5 rounded-lg bg-red-900/20 border border-red-500/20 text-red-400 text-sm">{r}</span>
                ))}
              </div>
            </div>
          )}
          {parsedProfile.cuisines.length > 0 && (
            <div className="bg-[#262626] rounded-xl p-4">
              <p className="text-[10px] uppercase tracking-widest text-[#ababab] font-semibold mb-3">Предпочтения кухни</p>
              <div className="flex flex-wrap gap-2">
                {parsedProfile.cuisines.map(c => (
                  <span key={c} className="px-3 py-1.5 rounded-lg bg-[#cefc20]/10 border border-[#cefc20]/30 text-[#cefc20] text-sm">{c}</span>
                ))}
              </div>
            </div>
          )}
          {(parsedProfile.home_address || parsedProfile.work_address) && (
            <div className="bg-[#262626] rounded-xl p-4">
              <p className="text-[10px] uppercase tracking-widest text-[#ababab] font-semibold mb-3">Адреса</p>
              <div className="space-y-2">
                {parsedProfile.home_address && (
                  <div className="flex items-center gap-2 text-sm text-[#ababab]">
                    <span className="material-symbols-outlined text-[#cefc20] text-base">home</span>
                    {parsedProfile.home_address}
                  </div>
                )}
                {parsedProfile.work_address && (
                  <div className="flex items-center gap-2 text-sm text-[#ababab]">
                    <span className="material-symbols-outlined text-[#cefc20] text-base">work</span>
                    {parsedProfile.work_address}
                  </div>
                )}
              </div>
            </div>
          )}
          {parsedProfile.trusted_venues.length > 0 && (
            <div className="bg-[#262626] rounded-xl p-4">
              <p className="text-[10px] uppercase tracking-widest text-[#ababab] font-semibold mb-3">Любимые места</p>
              <div className="flex flex-wrap gap-2">
                {parsedProfile.trusted_venues.map(v => (
                  <span key={v} className="px-3 py-1.5 rounded-lg bg-[#262626] border border-transparent text-[#ababab] text-sm">{v}</span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      <div className="fixed bottom-0 left-0 right-0 px-5 pb-8 pt-4 bg-gradient-to-t from-[#0e0e0e] via-[#0e0e0e]/95 to-transparent flex flex-col gap-3">
        <button
          onClick={handleProfileComplete}
          disabled={profileSaving}
          className="w-full py-5 bg-[#cefc20] text-[#506500] rounded-full font-bold text-lg shadow-[0_8px_32px_rgba(206,252,32,0.1)] active:scale-[0.98] transition-all disabled:opacity-50"
        >
          {profileSaving ? 'Сохраняю...' : 'Отлично!'}
        </button>
        <button
          onClick={() => setStep('ai-input')}
          className="w-full py-2 text-[#ababab] font-medium text-sm hover:text-[#ababab] transition-colors"
        >
          Изменить
        </button>
      </div>
      </div>
    </div>
  )
}
