import { useState, useEffect } from 'react'
import { authPhone, updateProfile, parseProfileText } from '../api/client'
import type { ParsedProfile } from '../api/client'
import { getTelegramWebApp } from '../telegram'
import type { TelegramContactRequestedEvent, TelegramWebAppLike } from '../telegram'

const AI_SUGGESTION_TAGS = [
  'Вегетарианец', 'Веган', 'Без глютена', 'Без лактозы',
  'Не ем острое', 'Люблю суши', 'Итальянская кухня', 'Грузинская кухня',
  'Без орехов', 'Халяль', 'Люблю завтраки', 'Морепродукты',
]

type Step = 'phone' | 'consents' | 'ai-input' | 'profile-review'

interface Props {
  onComplete: () => void
  skipPhone?: boolean
}

function getTgWebApp(): TelegramWebAppLike | null {
  return getTelegramWebApp()
}

export default function Onboarding({ onComplete, skipPhone = false }: Props) {
  const [step, setStep] = useState<Step>(skipPhone ? 'consents' : 'phone')
  const [phoneLoading, setPhoneLoading] = useState(false)
  const [phoneError, setPhoneError] = useState('')
  const [manualPhone, setManualPhone] = useState('')
  const [showManual, setShowManual] = useState(false)

  const [consentTerms, setConsentTerms] = useState(false)
  const [consentData, setConsentData] = useState(false)
  const [consentFood, setConsentFood] = useState(false)
  const [consentMarketing, setConsentMarketing] = useState(false)
  const [consentSaving, setConsentSaving] = useState(false)

  const [aiInput, setAiInput] = useState('')
  const [parsing, setParsing] = useState(false)
  const [parsedProfile, setParsedProfile] = useState<ParsedProfile | null>(null)
  const [profileSaving, setProfileSaving] = useState(false)

  const handleRequestPhone = () => {
    const tg = getTgWebApp()
    if (tg?.requestContact && tg.onEvent && tg.offEvent) {
      const onEvent = tg.onEvent
      const offEvent = tg.offEvent
      const requestContact = tg.requestContact
      setPhoneLoading(true)
      const handler = async (data: TelegramContactRequestedEvent) => {
        offEvent('contactRequested', handler)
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
      onEvent('contactRequested', handler)
      requestContact()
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

  const handleConsents = async () => {
    setConsentSaving(true)
    try {
      await updateProfile({
        consent_terms: consentTerms ? 1 : 0,
        consent_data: consentData ? 1 : 0,
        consent_food_prefs: consentFood ? 1 : 0,
        consent_marketing: consentMarketing ? 1 : 0,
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

  // Auto-trigger phone request on Telegram WebApp mount
  useEffect(() => {
    if (skipPhone) return
    const tg = getTgWebApp()
    if (tg?.requestContact) {
      handleRequestPhone()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // ── Phone step ──
  if (step === 'phone') {
    return (
      <div className="relative min-h-screen bg-[#181210] flex flex-col justify-center overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_50%_0%,rgba(43,23,0,0.6)_0%,transparent_70%)] pointer-events-none" />

        <header className="absolute top-0 w-full flex justify-center items-center px-6 h-20">
          <div className="flex items-center gap-3 px-5 py-2 rounded-full border border-white/10 bg-[#251e1c]/60 backdrop-blur-md">
            <span className="material-symbols-outlined text-[#e6c097] text-xl">restaurant_menu</span>
            <span className="font-['Noto_Serif'] text-lg font-bold text-[#ede0dc]">Food Concierge</span>
          </div>
        </header>

        <main className="relative z-10 px-5 py-24 w-full max-w-sm mx-auto">
          <div className="glass-panel p-8 rounded-2xl shadow-2xl">
            <div className="space-y-4 mb-8 text-center">
              <h2 className="font-['Noto_Serif'] text-3xl font-bold text-[#ede0dc] leading-tight">
                Поможем быстро выбрать, где поесть.
              </h2>
              <p className="text-[#9b8f83] text-base leading-relaxed">
                Сохраним профиль — рекомендации станут точнее.
              </p>
            </div>

            <div className="flex flex-col gap-4">
              {!showManual ? (
                <button
                  onClick={handleRequestPhone}
                  disabled={phoneLoading}
                  className="flex items-center justify-between p-5 rounded-xl bg-gradient-to-b from-[#5c2a0a] to-[#3b1a05] text-[#e6c097] font-bold text-lg shadow-lg active:scale-[0.98] transition-all disabled:opacity-50"
                >
                  <div className="flex flex-col items-start text-left">
                    <span className="text-lg font-bold">
                      {phoneLoading ? 'Ожидание...' : 'Войти через Telegram'}
                    </span>
                    <span className="text-xs font-normal text-[#e6c097]/60">Поделиться номером телефона</span>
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
                    className="w-full py-4 px-5 rounded-xl bg-[#3b3331] border border-[#4f453c] outline-none text-[#ede0dc] text-lg placeholder:text-[#9b8f83] focus:border-[#e6c097]/40 transition-colors"
                  />
                  <button
                    onClick={handleManualPhone}
                    disabled={phoneLoading}
                    className="w-full py-4 bg-[#e6c097] text-[#432b0e] rounded-xl font-bold disabled:opacity-50"
                  >
                    {phoneLoading ? 'Сохраняю...' : 'Продолжить'}
                  </button>
                </div>
              )}

              <button
                onClick={handleGuestSkip}
                className="flex items-center justify-between p-5 rounded-xl border border-white/10 bg-white/5 text-[#ede0dc] font-bold text-lg active:scale-[0.98] transition-all"
              >
                <div className="flex flex-col items-start text-left">
                  <span className="text-lg font-bold">Попробовать сейчас</span>
                  <span className="text-xs font-normal text-[#9b8f83]">Без сохранения профиля</span>
                </div>
                <span className="material-symbols-outlined text-3xl text-[#9b8f83]">arrow_forward</span>
              </button>
            </div>

            {phoneError && (
              <div className="mt-4 px-4 py-3 rounded-lg bg-[#832b1b]/40 border border-[#ffb4a5]/20 text-[#ffb4a5] text-sm">
                {phoneError}
              </div>
            )}

            {!showManual && (
              <button
                onClick={() => setShowManual(true)}
                className="w-full mt-4 text-sm text-[#9b8f83] hover:text-[#d2c4b8] transition-colors text-center"
              >
                Ввести номер вручную
              </button>
            )}
          </div>

          <div className="mt-6 flex justify-center gap-2">
            <div className="w-8 h-1 bg-[#e6c097] rounded-full" />
            <div className="w-2 h-1 bg-white/20 rounded-full" />
            <div className="w-2 h-1 bg-white/20 rounded-full" />
            <div className="w-2 h-1 bg-white/20 rounded-full" />
          </div>
        </main>
      </div>
    )
  }

  // ── Consents step ──
  if (step === 'consents') {
    return (
      <div className="min-h-screen bg-[#181210] px-5 pt-12 pb-32">
        <div className="mb-8">
          <div className="flex items-center gap-1.5 mb-4">
            <div className="h-1 w-5 bg-[#4f453c] rounded-full" />
            <div className="h-1 w-8 bg-[#e6c097] rounded-full" />
            <div className="h-1 w-5 bg-[#4f453c] rounded-full" />
            <div className="h-1 w-5 bg-[#4f453c] rounded-full" />
            <span className="ml-2 text-[10px] uppercase tracking-widest text-[#9b8f83] font-semibold">Шаг 2 из 4</span>
          </div>
          <h2 className="font-['Noto_Serif'] text-3xl font-bold text-[#ede0dc] mb-2">
            Ваши согласия
          </h2>
          <p className="text-[#9b8f83] text-sm">Ваша безопасность — наш приоритет.</p>
        </div>

        <div className="space-y-3 mb-8">
          {([
            { label: 'Принимаю пользовательское соглашение', val: consentTerms, set: setConsentTerms, required: true },
            { label: 'Соглашаюсь на обработку данных для работы сервиса', val: consentData, set: setConsentData, required: true },
            { label: 'Разрешаю учитывать мои пожелания по еде', val: consentFood, set: setConsentFood, required: false },
            { label: 'Хочу получать рекомендации и обновления', val: consentMarketing, set: setConsentMarketing, required: false },
          ] as { label: string; val: boolean; set: (v: boolean) => void; required: boolean }[]).map(({ label, val, set, required }) => (
            <div
              key={label}
              onClick={() => set(!val)}
              className={`flex items-start gap-4 p-4 rounded-xl cursor-pointer transition-colors ${
                val ? 'bg-[#2b1700]/60 border border-[#e6c097]/20' : 'bg-[#251e1c]'
              }`}
            >
              <div
                className={`mt-0.5 w-6 h-6 rounded-full border-2 flex items-center justify-center shrink-0 transition-colors ${
                  val ? 'bg-[#e6c097] border-[#e6c097]' : 'border-[#4f453c]'
                }`}
              >
                {val && <span className="material-symbols-outlined text-[#432b0e] text-sm ms-fill">check</span>}
              </div>
              <span className="text-sm text-[#d2c4b8] leading-snug">
                {label}
                {required && <span className="text-[#ffb4a5] ml-1">*</span>}
              </span>
            </div>
          ))}
        </div>

        <button
          onClick={handleConsents}
          disabled={!consentTerms || !consentData || consentSaving}
          className="w-full py-5 bg-[#e6c097] text-[#432b0e] rounded-xl font-bold text-lg shadow-[0_8px_32px_rgba(230,192,151,0.15)] active:scale-[0.98] transition-all disabled:opacity-40"
        >
          {consentSaving ? 'Сохраняю...' : 'Продолжить'}
        </button>
      </div>
    )
  }

  // ── AI Input step ──
  if (step === 'ai-input') {
    const addTag = (tag: string) => {
      setAiInput(prev => prev.trim() ? `${prev.trim()}, ${tag}` : tag)
    }

    return (
      <div className="min-h-screen bg-[#181210] px-5 pt-12 pb-40">
        <div className="flex items-center gap-1.5 mb-8">
          <div className="h-1 w-5 bg-[#4f453c] rounded-full" />
          <div className="h-1 w-5 bg-[#4f453c] rounded-full" />
          <div className="h-1 w-8 bg-[#e6c097] rounded-full" />
          <div className="h-1 w-5 bg-[#4f453c] rounded-full" />
          <span className="ml-2 text-[10px] uppercase tracking-widest text-[#9b8f83] font-semibold">Шаг 3 из 4</span>
        </div>

        <section className="mb-8">
          <p className="text-[10px] uppercase tracking-widest text-[#e6c097] mb-2">Ваши предпочтения</p>
          <h1 className="font-['Noto_Serif'] text-3xl text-[#ede0dc] font-bold leading-tight mb-3">
            Что вы хотите,<br />чтобы я запомнил?
          </h1>
          <p className="text-[#9b8f83] text-sm leading-relaxed">
            Расскажите своими словами — я разберусь.
          </p>
        </section>

        <div className="space-y-6">
          <textarea
            value={aiInput}
            onChange={e => setAiInput(e.target.value)}
            placeholder="Я вегетарианец, люблю японскую кухню. Не ем острое. Работаю в центре города..."
            rows={5}
            className="w-full py-4 px-4 rounded-xl bg-[#251e1c] border border-[#4f453c]/50 outline-none text-[#ede0dc] placeholder:text-[#9b8f83] focus:border-[#e6c097]/40 transition-colors resize-none leading-relaxed"
          />

          <div>
            <p className="text-[10px] uppercase tracking-widest text-[#9b8f83] font-semibold mb-3">Быстро добавить</p>
            <div className="flex flex-wrap gap-2">
              {AI_SUGGESTION_TAGS.map(tag => (
                <button
                  key={tag}
                  onClick={() => addTag(tag)}
                  className="px-3 py-1.5 rounded-lg bg-[#251e1c] border border-[#4f453c]/50 text-[#d2c4b8] text-sm hover:border-[#e6c097]/40 hover:text-[#e6c097] active:scale-95 transition-all"
                >
                  + {tag}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="fixed bottom-0 left-0 right-0 px-5 pb-8 pt-4 bg-gradient-to-t from-[#181210] via-[#181210]/95 to-transparent flex flex-col gap-3">
          <button
            onClick={() => handleAiInputSubmit(false)}
            disabled={parsing}
            className="w-full py-5 bg-[#e6c097] text-[#432b0e] rounded-xl font-bold text-lg shadow-[0_8px_32px_rgba(230,192,151,0.15)] active:scale-[0.98] transition-all disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {parsing ? (
              <>
                <div className="animate-spin w-5 h-5 border-2 border-[#432b0e] border-t-transparent rounded-full" />
                Запоминаю...
              </>
            ) : 'Продолжить'}
          </button>
          <button
            onClick={() => handleAiInputSubmit(true)}
            className="w-full py-2 text-[#9b8f83] font-medium text-sm hover:text-[#d2c4b8] transition-colors"
          >
            Пропустить
          </button>
        </div>
      </div>
    )
  }

  // ── Profile Review step ──
  return (
    <div className="min-h-screen bg-[#181210] px-5 pt-12 pb-40">
      <div className="flex items-center gap-1.5 mb-8">
        <div className="h-1 w-5 bg-[#4f453c] rounded-full" />
        <div className="h-1 w-5 bg-[#4f453c] rounded-full" />
        <div className="h-1 w-5 bg-[#4f453c] rounded-full" />
        <div className="h-1 w-8 bg-[#e6c097] rounded-full" />
        <span className="ml-2 text-[10px] uppercase tracking-widest text-[#9b8f83] font-semibold">Шаг 4 из 4</span>
      </div>

      <section className="mb-8">
        <p className="text-[10px] uppercase tracking-widest text-[#e6c097] mb-2">Готово</p>
        <h1 className="font-['Noto_Serif'] text-3xl text-[#ede0dc] font-bold leading-tight mb-3">
          Вот что я<br />запомнил о вас
        </h1>
        {!parsedProfile && (
          <p className="text-[#9b8f83] text-sm leading-relaxed">
            Профиль пустой — можно заполнить позже в разделе «Профиль».
          </p>
        )}
      </section>

      {parsedProfile && (
        <div className="space-y-4 mb-8">
          {parsedProfile.restrictions.length > 0 && (
            <div className="bg-[#251e1c] rounded-xl p-4">
              <p className="text-[10px] uppercase tracking-widest text-[#9b8f83] font-semibold mb-3">Ограничения</p>
              <div className="flex flex-wrap gap-2">
                {parsedProfile.restrictions.map(r => (
                  <span key={r} className="px-3 py-1.5 rounded-lg bg-[#832b1b]/30 border border-[#ffb4a5]/20 text-[#ffb4a5] text-sm">{r}</span>
                ))}
              </div>
            </div>
          )}
          {parsedProfile.cuisines.length > 0 && (
            <div className="bg-[#251e1c] rounded-xl p-4">
              <p className="text-[10px] uppercase tracking-widest text-[#9b8f83] font-semibold mb-3">Предпочтения кухни</p>
              <div className="flex flex-wrap gap-2">
                {parsedProfile.cuisines.map(c => (
                  <span key={c} className="px-3 py-1.5 rounded-lg bg-[#2b1700]/60 border border-[#e6c097]/30 text-[#e6c097] text-sm">{c}</span>
                ))}
              </div>
            </div>
          )}
          {(parsedProfile.home_address || parsedProfile.work_address) && (
            <div className="bg-[#251e1c] rounded-xl p-4">
              <p className="text-[10px] uppercase tracking-widest text-[#9b8f83] font-semibold mb-3">Адреса</p>
              <div className="space-y-2">
                {parsedProfile.home_address && (
                  <div className="flex items-center gap-2 text-sm text-[#d2c4b8]">
                    <span className="material-symbols-outlined text-[#e6c097] text-base">home</span>
                    {parsedProfile.home_address}
                  </div>
                )}
                {parsedProfile.work_address && (
                  <div className="flex items-center gap-2 text-sm text-[#d2c4b8]">
                    <span className="material-symbols-outlined text-[#e6c097] text-base">work</span>
                    {parsedProfile.work_address}
                  </div>
                )}
              </div>
            </div>
          )}
          {parsedProfile.trusted_venues.length > 0 && (
            <div className="bg-[#251e1c] rounded-xl p-4">
              <p className="text-[10px] uppercase tracking-widest text-[#9b8f83] font-semibold mb-3">Любимые места</p>
              <div className="flex flex-wrap gap-2">
                {parsedProfile.trusted_venues.map(v => (
                  <span key={v} className="px-3 py-1.5 rounded-lg bg-[#251e1c] border border-[#4f453c]/50 text-[#d2c4b8] text-sm">{v}</span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      <div className="fixed bottom-0 left-0 right-0 px-5 pb-8 pt-4 bg-gradient-to-t from-[#181210] via-[#181210]/95 to-transparent flex flex-col gap-3">
        <button
          onClick={handleProfileComplete}
          disabled={profileSaving}
          className="w-full py-5 bg-[#e6c097] text-[#432b0e] rounded-xl font-bold text-lg shadow-[0_8px_32px_rgba(230,192,151,0.15)] active:scale-[0.98] transition-all disabled:opacity-50"
        >
          {profileSaving ? 'Сохраняю...' : 'Отлично!'}
        </button>
        <button
          onClick={() => setStep('ai-input')}
          className="w-full py-2 text-[#9b8f83] font-medium text-sm hover:text-[#d2c4b8] transition-colors"
        >
          Изменить
        </button>
      </div>
    </div>
  )
}
