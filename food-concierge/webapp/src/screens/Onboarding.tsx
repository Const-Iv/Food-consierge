import { useState, useEffect } from 'react'
import { authPhone, updateProfile, parseProfileText } from '../api/client'
import type { ParsedProfile } from '../api/client'

/* ── Stitch Design Tokens ──
   bg:      #fefccf (cream)
   primary: #9f402d (terracotta)
   primary-container: #e2725b
   surface-container: #f2f0c4
   surface-container-low: #f8f6c9
   on-surface: #1d1d03
   on-surface-variant: #56423e
   outline: #89726d
   headline font: Noto Serif
   body font: Inter
*/

const AI_SUGGESTION_TAGS = [
  'Вегетарианец', 'Веган', 'Без глютена', 'Без лактозы',
  'Не ем острое', 'Люблю суши', 'Итальянская кухня', 'Грузинская кухня',
  'Без орехов', 'Халяль', 'Люблю завтраки', 'Морепродукты',
]

const CONSENT_ITEMS = [
  { id: 'terms', label: 'Принимаю пользовательское соглашение', tag: 'обязательно', required: true, desc: 'Мы используем их, чтобы сделать ваш опыт лучше и безопаснее.' },
  { id: 'data', label: 'Соглашаюсь на обработку персональных данных', tag: 'обязательно', required: true, desc: 'Что мы сохраняем: аллергии, пожелания, любимые заведения.' },
  { id: 'food', label: 'Разрешаю учитывать пожелания и ограничения', tag: 'рекомендуется', required: false, desc: 'Это позволит подбирать точнее.' },
  { id: 'marketing', label: 'Получать рекомендации и обновления', tag: 'по желанию', required: false, desc: 'Необязательно, но полезно.' },
] as const

type Step = 'welcome' | 'phone' | 'consents' | 'ai-input' | 'profile-review'

interface Props {
  onComplete: () => void
  skipPhone?: boolean
}

function getTgWebApp(): any {
  try { return (window as any).Telegram?.WebApp } catch { return null }
}

// ── Shared Layout Components ──

function Header({ onBack }: { onBack?: () => void }) {
  return (
    <header className="sticky top-0 z-50 flex items-center justify-between px-6 py-4 bg-[#fefccf]">
      {onBack ? (
        <button onClick={onBack} className="p-1 active:scale-95 transition-transform">
          <span className="material-symbols-outlined text-[#9f402d]">arrow_back</span>
        </button>
      ) : <div className="w-8" />}
      <h1 className="font-serif italic text-xl text-[#9f402d]">Тур-де-Кафе</h1>
      <div className="w-8" />
    </header>
  )
}

function PrimaryButton({ onClick, disabled, children }: { onClick: () => void; disabled?: boolean; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className="w-full py-4 px-6 bg-gradient-to-br from-[#9f402d] to-[#e2725b] text-white font-semibold rounded-full shadow-[0_8px_24px_rgba(159,64,45,0.2)] active:scale-95 transition-all disabled:opacity-40 flex items-center justify-center gap-2"
    >
      {children}
    </button>
  )
}

export default function Onboarding({ onComplete, skipPhone = false }: Props) {
  const [step, setStep] = useState<Step>('welcome')
  const [phoneLoading, setPhoneLoading] = useState(false)
  const [phoneError, setPhoneError] = useState('')
  const [manualPhone, setManualPhone] = useState('')
  const [showManual, setShowManual] = useState(false)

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

  const handleGuestSkip = async () => {
    try {
      const tg = getTgWebApp()
      const tgId = tg?.initDataUnsafe?.user?.id?.toString() ?? '0'
      if (tgId !== '0') await authPhone(`tg_${tgId}`, tgId)
      await updateProfile({ is_guest: 1, onboarding_done: 1 })
    } catch { /* best-effort */ }
    onComplete()
  }

  const handleStartFull = () => {
    if (skipPhone) {
      setStep('consents')
    } else {
      setStep('phone')
    }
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
      <div className="relative min-h-screen flex flex-col justify-end bg-[#fefccf]">
        {/* Hero background */}
        <div className="absolute inset-0 z-0">
          <div className="w-full h-full bg-gradient-to-b from-[#2d1810] via-[#5a2d1a] to-[#1d1d03]" />
          <div className="absolute inset-0 bg-gradient-to-t from-transparent via-transparent to-[rgba(29,29,3,0)] opacity-60" />
        </div>

        <header className="absolute top-0 w-full z-50 flex justify-center items-center px-6 h-16">
          <div className="flex items-center gap-3">
            <span className="material-symbols-outlined text-[#9f402d] text-xl">menu_book</span>
            <h1 className="font-serif italic text-xl text-[#9f402d]">Тур-де-Кафе</h1>
          </div>
        </header>

        {/* Glass panel */}
        <div className="relative z-10 px-6 pb-12 pt-32 max-w-md mx-auto w-full">
          <div className="p-8 rounded-2xl shadow-[0_8px_32px_rgba(29,29,3,0.1)] border border-white/10" style={{ background: 'rgba(254,252,207,0.85)', backdropFilter: 'blur(24px)' }}>
            <div className="space-y-4 mb-10">
              <h2 className="font-serif text-3xl font-bold text-[#1d1d03] leading-tight tracking-tight">
                Поможем быстро выбрать, где поесть сейчас.
              </h2>
              <p className="text-[#56423e] text-base leading-relaxed">
                Можно сразу решить текущий запрос. А если хотите более точные рекомендации — сохраните свои предпочтения.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-4">
              <button
                onClick={handleGuestSkip}
                className="group relative flex flex-col items-start p-6 bg-[#9f402d] text-white rounded-2xl active:scale-[0.98] transition-all shadow-lg shadow-[#9f402d]/20 overflow-hidden"
              >
                <div className="absolute top-0 right-0 p-4 opacity-20">
                  <span className="material-symbols-outlined text-5xl">restaurant_menu</span>
                </div>
                <span className="text-xl font-bold mb-1">Выбрать сейчас</span>
                <span className="text-sm text-white/80">Быстрый запрос без регистрации</span>
              </button>

              <button
                onClick={handleStartFull}
                className="group relative flex flex-col items-start p-6 bg-[#e6e5b9] text-[#1d1d03] rounded-2xl active:scale-[0.98] transition-all border border-[#ddc0ba]/30 overflow-hidden"
              >
                <div className="absolute top-0 right-0 p-4 opacity-10">
                  <span className="material-symbols-outlined text-5xl">settings_heart</span>
                </div>
                <span className="text-xl font-bold mb-1">Настроить точнее</span>
                <span className="text-sm text-[#56423e]">Сохранить профиль и получать более точные рекомендации</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    )
  }

  // ── Phone step ──
  if (step === 'phone') {
    return (
      <div className="min-h-screen bg-[#fefccf] flex flex-col">
        <Header onBack={() => setStep('welcome')} />

        <main className="flex-1 px-6 pt-4 pb-8 max-w-md mx-auto w-full">
          {/* Logo */}
          <div className="flex justify-center mb-6">
            <div className="w-16 h-16 rounded-full bg-[#ffdad3] flex items-center justify-center">
              <span className="material-symbols-outlined text-[#9f402d] text-3xl">local_cafe</span>
            </div>
          </div>

          <h2 className="font-serif text-2xl font-bold text-[#1d1d03] mb-2 text-center">
            Войти по номеру телефона
          </h2>
          <p className="text-[#56423e] text-sm text-center mb-8">
            Сохраним ваши настройки и будем подбирать точнее на следующих запросах.
          </p>

          {/* Phone input */}
          <div className="mb-6">
            <label className="text-[#56423e] text-sm font-medium mb-2 block">Номер телефона</label>
            <div className="flex items-center gap-2 bg-[#f2f0c4] rounded-2xl px-4 py-3 border border-[#ddc0ba] focus-within:border-[#9f402d] transition-colors">
              <span className="text-[#1d1d03] font-medium text-base shrink-0">+7</span>
              <input
                type="tel"
                inputMode="numeric"
                value={manualPhone}
                onChange={e => setManualPhone(e.target.value.replace(/\D/g, '').slice(0, 10))}
                onKeyDown={e => e.key === 'Enter' && handleManualPhone()}
                placeholder="(900) 000-00-00"
                className="flex-1 bg-transparent outline-none text-[#1d1d03] text-base placeholder:text-[#89726d]"
                disabled={!showManual && !!getTgWebApp()?.requestContact}
              />
            </div>
          </div>

          {!showManual && getTgWebApp()?.requestContact ? (
            <div className="space-y-3">
              <button
                onClick={handleRequestPhone}
                disabled={phoneLoading}
                className="w-full flex items-center justify-between p-5 rounded-2xl bg-[#f8f6c9] border border-[#ddc0ba] text-[#1d1d03] active:scale-[0.98] transition-all disabled:opacity-50"
              >
                <div className="flex flex-col items-start text-left">
                  <span className="text-base font-bold">{phoneLoading ? 'Ожидание...' : 'Отправить код через Telegram'}</span>
                  <span className="text-xs text-[#56423e]">Поделиться номером телефона</span>
                </div>
                <span className="material-symbols-outlined text-[#9f402d] text-2xl">smartphone</span>
              </button>
              <button
                onClick={() => setShowManual(true)}
                className="w-full text-sm text-[#9f402d] font-medium py-2 hover:opacity-80 transition-opacity text-center"
              >
                Ввести номер вручную
              </button>
            </div>
          ) : (
            <PrimaryButton onClick={handleManualPhone} disabled={phoneLoading || manualPhone.length < 10}>
              {phoneLoading ? 'Сохраняю...' : 'Продолжить →'}
            </PrimaryButton>
          )}

          {phoneError && (
            <div className="mt-4 px-4 py-3 rounded-2xl bg-[#ffdad6] border border-[#ba1a1a]/20 text-[#93000a] text-sm">
              {phoneError}
            </div>
          )}

          {/* Skip link */}
          <button
            onClick={handleGuestSkip}
            className="w-full mt-6 text-sm text-[#56423e] font-medium py-2 hover:opacity-80 transition-opacity text-center"
          >
            Продолжить как гость
          </button>
        </main>

        <div className="px-6 py-4 text-center">
          <p className="text-[#89726d] text-xs uppercase tracking-widest">Ваша приватность — наш приоритет</p>
        </div>
      </div>
    )
  }

  // ── Consents step ──
  if (step === 'consents') {
    const requiredMet = CONSENT_ITEMS.filter(c => c.required).every(c => consents[c.id])
    return (
      <div className="min-h-screen bg-[#fefccf] flex flex-col">
        <header className="sticky top-0 z-50 flex items-center justify-between px-6 py-4 bg-[#fefccf]">
          <div className="w-8" />
          <h1 className="font-serif italic text-xl text-[#9f402d]">Tour-de-Cafe</h1>
          <button onClick={handleGuestSkip} className="p-1 active:scale-95 transition-transform">
            <span className="material-symbols-outlined text-[#56423e]">close</span>
          </button>
        </header>

        <main className="flex-1 px-6 pt-4 pb-32 max-w-md mx-auto w-full">
          <h2 className="font-serif text-2xl font-bold text-[#9f402d] mb-2">
            Ваши согласия
          </h2>
          <p className="text-[#56423e] text-sm mb-8">
            Для работы сервиса нам нужно несколько разрешений. Мы используем их, чтобы сделать ваш опыт лучше и безопаснее.
          </p>

          <div className="space-y-3 mb-8">
            {CONSENT_ITEMS.map(item => (
              <button
                key={item.id}
                onClick={() => toggleConsent(item.id)}
                className="w-full flex items-start gap-3 p-4 bg-[#f2f0c4] rounded-2xl text-left transition-all active:scale-[0.98] hover:bg-[#eceabe]"
              >
                <span
                  className={`material-symbols-outlined text-2xl shrink-0 mt-0.5 transition-colors ${
                    consents[item.id] ? 'text-[#9f402d]' : 'text-[#89726d]'
                  }`}
                  style={consents[item.id] ? { fontVariationSettings: "'FILL' 1" } : undefined}
                >
                  {consents[item.id] ? 'check_circle' : 'radio_button_unchecked'}
                </span>
                <div className="flex-1 min-w-0">
                  <span className="text-sm text-[#1d1d03] font-medium leading-snug block">{item.label}</span>
                  <span className={`text-xs mt-0.5 block ${item.required ? 'text-[#9f402d]' : 'text-[#56423e]'}`}>
                    ({item.tag})
                  </span>
                  <span className="text-xs text-[#56423e]/70 mt-1 block">{item.desc}</span>
                </div>
              </button>
            ))}
          </div>

          <PrimaryButton onClick={handleConsents} disabled={!requiredMet || consentSaving}>
            {consentSaving ? 'Сохраняю...' : 'Продолжить'}
          </PrimaryButton>
        </main>
      </div>
    )
  }

  // ── AI Input step (Preferences) ──
  if (step === 'ai-input') {
    const addTag = (tag: string) => {
      setAiInput(prev => prev.trim() ? `${prev.trim()}, ${tag}` : tag)
    }

    return (
      <div className="min-h-screen bg-[#fefccf] flex flex-col">
        <Header onBack={() => setStep('consents')} />

        <div className="px-6 pt-1 pb-2">
          <span className="text-[10px] uppercase tracking-widest text-[#56423e] font-semibold">Шаг 3 из 4</span>
        </div>

        <main className="flex-1 px-6 pt-2 pb-40 max-w-md mx-auto w-full">
          <h2 className="font-serif text-2xl font-bold text-[#1d1d03] leading-tight mb-2">
            Что вы хотите, чтобы я про вас запомнил?
          </h2>
          <p className="text-[#56423e] text-sm leading-relaxed mb-6">
            Напишите в свободной форме: аллергии, пожелания, любимые заведения, адрес дома или работы и всё, что важно учитывать.
          </p>

          <textarea
            value={aiInput}
            onChange={e => setAiInput(e.target.value)}
            placeholder="Я вегетарианец, люблю японскую кухню. Не ем острое. Работаю в центре города..."
            rows={5}
            className="w-full py-4 px-4 rounded-2xl bg-[#f2f0c4] border border-[#ddc0ba] outline-none text-[#1d1d03] placeholder:text-[#89726d] focus:border-[#9f402d] transition-colors resize-none leading-relaxed text-base"
          />

          {/* Hint chips */}
          <div className="mt-4">
            <div className="flex items-center gap-2 mb-3">
              <span className="material-symbols-outlined text-[#9f402d] text-base">favorite</span>
              <span className="text-xs text-[#56423e] font-medium">Любимые вкусы</span>
              <span className="material-symbols-outlined text-[#9f402d] text-base ml-3">warning</span>
              <span className="text-xs text-[#56423e] font-medium">Ограничения</span>
              <span className="material-symbols-outlined text-[#9f402d] text-base ml-3">work</span>
              <span className="text-xs text-[#56423e] font-medium">Локации</span>
            </div>
          </div>

          <div className="mt-4">
            <p className="text-xs text-[#56423e] font-semibold mb-3 uppercase tracking-wider">Быстро добавить</p>
            <div className="flex flex-wrap gap-2">
              {AI_SUGGESTION_TAGS.map(tag => (
                <button
                  key={tag}
                  onClick={() => addTag(tag)}
                  className="px-3 py-1.5 rounded-full bg-[#f8f6c9] border border-[#ddc0ba] text-[#56423e] text-sm hover:border-[#9f402d] hover:text-[#9f402d] active:scale-95 transition-all"
                >
                  + {tag}
                </button>
              ))}
            </div>
          </div>
        </main>

        <div className="fixed bottom-0 left-0 right-0 px-6 pb-8 pt-4 bg-gradient-to-t from-[#fefccf] via-[#fefccf]/95 to-transparent flex flex-col gap-3">
          <PrimaryButton onClick={() => handleAiInputSubmit(false)} disabled={parsing}>
            {parsing ? (
              <>
                <div className="animate-spin w-5 h-5 border-2 border-white border-t-transparent rounded-full" />
                Запоминаю...
              </>
            ) : (
              <>Сохранить и продолжить →</>
            )}
          </PrimaryButton>
          <button
            onClick={() => handleAiInputSubmit(true)}
            className="w-full py-2 text-[#9f402d] font-medium text-sm hover:opacity-80 transition-opacity uppercase tracking-wider"
          >
            Пропустить
          </button>
        </div>
      </div>
    )
  }

  // ── Profile Review step ──
  return (
    <div className="min-h-screen bg-[#fefccf] flex flex-col">
      <header className="sticky top-0 z-50 flex items-center justify-between px-6 py-4 bg-[#fefccf]">
        <div className="w-8" />
        <h1 className="font-serif italic text-xl text-[#9f402d]">Тур-де-Кафе</h1>
        <button onClick={handleProfileComplete} className="p-1 active:scale-95 transition-transform">
          <span className="material-symbols-outlined text-[#56423e]">close</span>
        </button>
      </header>

      <main className="flex-1 px-6 pt-4 pb-40 max-w-md mx-auto w-full">
        <h2 className="font-serif text-2xl font-bold text-[#1d1d03] leading-tight mb-2">
          Вот что я запомнил о вас
        </h2>
        <p className="text-[#56423e] text-sm leading-relaxed mb-8">
          {parsedProfile
            ? 'Проверьте ваши предпочтения, чтобы рекомендации были максимально точными.'
            : 'Профиль пустой — можно заполнить позже в разделе «Профиль».'}
        </p>

        {parsedProfile && (
          <div className="w-full bg-[#f2f0c4] rounded-2xl p-6 shadow-[0_4px_24px_rgba(29,29,3,0.06)] space-y-6">
            {parsedProfile.restrictions.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-[#1d1d03] mb-3 flex items-center gap-2">
                  <span className="material-symbols-outlined text-base">block</span>
                  Ограничения
                </h3>
                <div className="flex flex-wrap gap-2">
                  {parsedProfile.restrictions.map(r => (
                    <span key={r} className="px-3 py-1.5 rounded-full bg-[#ffdad6] text-[#93000a] text-sm">{r}</span>
                  ))}
                </div>
              </div>
            )}
            {parsedProfile.cuisines.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-[#1d1d03] mb-3 flex items-center gap-2">
                  <span className="material-symbols-outlined text-base">favorite</span>
                  Предпочтения
                </h3>
                <div className="flex flex-wrap gap-2">
                  {parsedProfile.cuisines.map(c => (
                    <span key={c} className="px-3 py-1.5 rounded-full bg-[#ffdfa0] text-[#5c4300] text-sm">{c}</span>
                  ))}
                </div>
              </div>
            )}
            {(parsedProfile.home_address || parsedProfile.work_address) && (
              <div>
                <h3 className="text-sm font-semibold text-[#1d1d03] mb-3 flex items-center gap-2">
                  <span className="material-symbols-outlined text-base">location_on</span>
                  Гео
                </h3>
                <div className="space-y-2">
                  {parsedProfile.home_address && (
                    <div className="flex items-center gap-2 text-sm text-[#56423e]">
                      <span className="material-symbols-outlined text-[#9f402d] text-base">home</span>
                      {parsedProfile.home_address}
                    </div>
                  )}
                  {parsedProfile.work_address && (
                    <div className="flex items-center gap-2 text-sm text-[#56423e]">
                      <span className="material-symbols-outlined text-[#9f402d] text-base">work</span>
                      {parsedProfile.work_address}
                    </div>
                  )}
                </div>
              </div>
            )}
            {parsedProfile.trusted_venues.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-[#1d1d03] mb-3 flex items-center gap-2">
                  <span className="material-symbols-outlined text-base">verified</span>
                  Любимые места
                </h3>
                <div className="flex flex-wrap gap-2">
                  {parsedProfile.trusted_venues.map(v => (
                    <span key={v} className="px-3 py-1.5 rounded-full bg-[#e6e5b9] text-[#1d1d03] text-sm">{v}</span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </main>

      <div className="fixed bottom-0 left-0 right-0 px-6 pb-8 pt-4 bg-gradient-to-t from-[#fefccf] via-[#fefccf]/95 to-transparent flex flex-col gap-3">
        <PrimaryButton onClick={handleProfileComplete} disabled={profileSaving}>
          {profileSaving ? 'Сохраняю...' : 'Всё верно'}
        </PrimaryButton>
        <button
          onClick={() => setStep('ai-input')}
          className="w-full py-2 text-[#9f402d] font-medium text-sm hover:opacity-80 transition-opacity uppercase tracking-widest"
        >
          Отредактировать
        </button>
      </div>
    </div>
  )
}
