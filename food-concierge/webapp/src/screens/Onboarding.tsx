import { useState } from 'react'
import { authPhone, updateProfile } from '../api/client'

const CUISINE_OPTIONS = [
  'Русская', 'Итальянская', 'Японская', 'Грузинская', 'Узбекская',
  'Китайская', 'Корейская', 'Мексиканская', 'Французская', 'Американская',
]

const RESTRICTION_OPTIONS = [
  'Без глютена', 'Без лактозы', 'Вегетарианское', 'Веганское',
  'Без орехов', 'Халяль', 'Кошерное', 'Без сахара',
]

type Step = 'phone' | 'consents' | 'profile'

interface Props {
  onComplete: () => void
}

function getTgWebApp(): any {
  try { return (window as any).Telegram?.WebApp } catch { return null }
}

export default function Onboarding({ onComplete }: Props) {
  const [step, setStep] = useState<Step>('phone')
  const [phoneLoading, setPhoneLoading] = useState(false)
  const [phoneError, setPhoneError] = useState('')
  const [manualPhone, setManualPhone] = useState('')
  const [showManual, setShowManual] = useState(false)

  // Consents step
  const [consentTerms, setConsentTerms] = useState(false)
  const [consentData, setConsentData] = useState(false)
  const [consentFood, setConsentFood] = useState(false)
  const [consentMarketing, setConsentMarketing] = useState(false)
  const [consentSaving, setConsentSaving] = useState(false)

  // Profile step
  const [cuisines, setCuisines] = useState<string[]>([])
  const [restrictions, setRestrictions] = useState<string[]>([])
  const [homeAddress, setHomeAddress] = useState('')
  const [workAddress, setWorkAddress] = useState('')
  const [notes, setNotes] = useState('')
  const [profileSaving, setProfileSaving] = useState(false)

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

  const handleConsents = async () => {
    setConsentSaving(true)
    try {
      await updateProfile({
        consent_terms: consentTerms ? 1 : 0,
        consent_data: consentData ? 1 : 0,
        consent_food_prefs: consentFood ? 1 : 0,
        consent_marketing: consentMarketing ? 1 : 0,
      })
    } catch { /* best-effort, proceed anyway */ }
    setStep('profile')
    setConsentSaving(false)
  }

  const handleProfileSave = async () => {
    setProfileSaving(true)
    try {
      await updateProfile({
        preferred_cuisines: cuisines,
        restrictions,
        home_address: homeAddress || undefined,
        work_address: workAddress || undefined,
        profile_notes: notes || undefined,
        onboarding_done: 1,
        is_guest: 0,
      })
      onComplete()
    } catch { onComplete() }
    setProfileSaving(false)
  }

  const toggleChip = (list: string[], item: string, setter: (v: string[]) => void) => {
    setter(list.includes(item) ? list.filter(x => x !== item) : [...list, item])
  }

  if (step === 'phone') {
    return (
      <div className="p-4 min-h-screen flex flex-col justify-center">
        <h1 className="text-2xl font-bold text-[#9f402d] mb-2">Food Concierge</h1>
        <p className="text-gray-600 mb-8">Сохраним профиль — рекомендации станут точнее.</p>

        {!showManual ? (
          <button
            onClick={handleRequestPhone}
            disabled={phoneLoading}
            className="w-full bg-[#9f402d] text-white py-3 rounded-lg font-medium disabled:opacity-50 mb-3"
          >
            {phoneLoading ? 'Ожидание...' : '📱 Поделиться номером'}
          </button>
        ) : (
          <div className="mb-3">
            <input
              type="tel"
              placeholder="+7 900 123 45 67"
              value={manualPhone}
              onChange={e => setManualPhone(e.target.value)}
              className="w-full border border-gray-300 rounded-lg p-3 mb-2"
            />
            <button
              onClick={handleManualPhone}
              disabled={phoneLoading}
              className="w-full bg-[#9f402d] text-white py-3 rounded-lg font-medium disabled:opacity-50"
            >
              {phoneLoading ? 'Сохраняю...' : 'Продолжить'}
            </button>
          </div>
        )}

        {phoneError && <p className="text-red-500 text-sm mt-2">{phoneError}</p>}

        {!showManual && (
          <button
            onClick={() => setShowManual(true)}
            className="text-sm text-gray-500 underline mt-2"
          >
            Ввести номер вручную
          </button>
        )}
      </div>
    )
  }

  if (step === 'consents') {
    return (
      <div className="p-4 pb-24">
        <h2 className="text-xl font-bold mb-6">Согласия</h2>

        {[
          { label: 'Принимаю пользовательское соглашение', val: consentTerms, set: setConsentTerms, required: true },
          { label: 'Соглашаюсь на обработку данных для работы сервиса', val: consentData, set: setConsentData, required: true },
          { label: 'Разрешаю учитывать мои пожелания по еде и ограничения', val: consentFood, set: setConsentFood, required: false },
          { label: 'Хочу получать рекомендации и обновления сервиса', val: consentMarketing, set: setConsentMarketing, required: false },
        ].map(({ label, val, set, required }) => (
          <label key={label} className="flex items-start gap-3 mb-4 cursor-pointer">
            <input
              type="checkbox"
              checked={val}
              onChange={e => set(e.target.checked)}
              className="mt-1 w-5 h-5 accent-[#9f402d]"
            />
            <span className="text-sm text-gray-700">
              {label}
              {required && <span className="text-red-500 ml-1">*</span>}
            </span>
          </label>
        ))}

        <button
          onClick={handleConsents}
          disabled={!consentTerms || !consentData || consentSaving}
          className="w-full bg-[#9f402d] text-white py-3 rounded-lg font-medium disabled:opacity-50"
        >
          {consentSaving ? 'Сохраняю...' : 'Продолжить'}
        </button>
      </div>
    )
  }

  // step === 'profile'
  return (
    <div className="p-4 pb-28">
      <h2 className="text-xl font-bold mb-2">Расскажите о себе</h2>
      <p className="text-gray-500 text-sm mb-6">Можно пропустить и заполнить позже в профиле.</p>

      <section className="mb-5">
        <h3 className="font-medium mb-2">Любимые кухни</h3>
        <div className="flex flex-wrap gap-2">
          {CUISINE_OPTIONS.map(c => (
            <button key={c} onClick={() => toggleChip(cuisines, c, setCuisines)}
              className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${
                cuisines.includes(c) ? 'bg-[#9f402d] text-white border-[#9f402d]' : 'bg-white border-gray-300 text-gray-700'
              }`}>
              {c}
            </button>
          ))}
        </div>
      </section>

      <section className="mb-5">
        <h3 className="font-medium mb-2">Ограничения</h3>
        <div className="flex flex-wrap gap-2">
          {RESTRICTION_OPTIONS.map(r => (
            <button key={r} onClick={() => toggleChip(restrictions, r, setRestrictions)}
              className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${
                restrictions.includes(r) ? 'bg-[#9f402d] text-white border-[#9f402d]' : 'bg-white border-gray-300 text-gray-700'
              }`}>
              {r}
            </button>
          ))}
        </div>
      </section>

      <section className="mb-4">
        <h3 className="font-medium mb-2">🏠 Адрес дома</h3>
        <input type="text" value={homeAddress} onChange={e => setHomeAddress(e.target.value)}
          placeholder="ул. Ленина, 5, Москва"
          className="w-full border border-gray-300 rounded-lg p-3 text-sm" />
      </section>

      <section className="mb-4">
        <h3 className="font-medium mb-2">💼 Адрес работы</h3>
        <input type="text" value={workAddress} onChange={e => setWorkAddress(e.target.value)}
          placeholder="Адмиралтейство, СПБ"
          className="w-full border border-gray-300 rounded-lg p-3 text-sm" />
      </section>

      <section className="mb-6">
        <h3 className="font-medium mb-2">📝 Заметки</h3>
        <textarea value={notes} onChange={e => setNotes(e.target.value)}
          placeholder="Доверяю ресторанам Новикова, не ем острое..."
          className="w-full border border-gray-300 rounded-lg p-3 text-sm h-20" />
      </section>

      <button onClick={handleProfileSave} disabled={profileSaving}
        className="w-full bg-[#9f402d] text-white py-3 rounded-lg font-medium disabled:opacity-50">
        {profileSaving ? 'Сохраняю...' : 'Готово'}
      </button>

      <button
        onClick={async () => {
          try { await updateProfile({ onboarding_done: 1, is_guest: 0 }) } catch { /* best-effort */ }
          onComplete()
        }}
        className="w-full text-sm text-gray-400 mt-3 py-2"
      >
        Пропустить
      </button>
    </div>
  )
}
