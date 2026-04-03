import { useEffect, useState } from 'react'
import { getProfile, updateProfile, getInterests, type InterestMeta } from '../api/client'

const CUISINE_OPTIONS = [
  'Русская', 'Итальянская', 'Японская', 'Грузинская', 'Узбекская',
  'Китайская', 'Корейская', 'Мексиканская', 'Индийская', 'Тайская',
  'Французская', 'Американская', 'Вьетнамская',
]

const RESTRICTION_OPTIONS = [
  'Без глютена', 'Без лактозы', 'Вегетарианское', 'Веганское',
  'Без орехов', 'Халяль', 'Кошерное', 'Без сахара',
]

const BUDGET_OPTIONS = [
  { label: 'До 500₽', value: 500 },
  { label: 'До 700₽', value: 700 },
  { label: 'До 1000₽', value: 1000 },
  { label: 'До 1500₽', value: 1500 },
  { label: 'До 2500₽', value: 2500 },
  { label: 'Без лимита', value: 0 },
]

export default function Profile() {
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [saveError, setSaveError] = useState('')

  const [cuisines, setCuisines] = useState<string[]>([])
  const [restrictions, setRestrictions] = useState<string[]>([])
  const [interests, setInterests] = useState<string[]>([])
  const [availableInterests, setAvailableInterests] = useState<InterestMeta[]>([])
  const [budget, setBudget] = useState<number>(0)
  const [homeAddress, setHomeAddress] = useState('')
  const [workAddress, setWorkAddress] = useState('')
  const [notes, setNotes] = useState('')

  useEffect(() => {
    getProfile()
      .then(data => {
        setCuisines(data.preferred_cuisines ?? [])
        setRestrictions(data.restrictions ?? [])
        setBudget(data.budget_max ?? 0)
        setHomeAddress(data.home_address ?? '')
        setWorkAddress(data.work_address ?? '')
        setNotes(data.profile_notes ?? '')
      })
      .catch(() => {})
      .finally(() => setLoading(false))
    getInterests().then(setAvailableInterests).catch(() => {})
  }, [])

  const toggleChip = (list: string[], item: string, setter: (v: string[]) => void) => {
    setter(list.includes(item) ? list.filter(x => x !== item) : [...list, item])
  }

  const handleSave = async () => {
    setSaving(true)
    setSaved(false)
    setSaveError('')
    try {
      await updateProfile({
        preferred_cuisines: cuisines,
        restrictions,
        budget_max: budget !== null ? budget : undefined,
        home_address: homeAddress || undefined,
        work_address: workAddress || undefined,
        profile_notes: notes || undefined,
      })
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
    } catch {
      setSaveError('Не удалось сохранить. Попробуй ещё раз.')
    }
    setSaving(false)
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-[#181210]">
        <div className="animate-spin w-8 h-8 border-2 border-[#e6c097] border-t-transparent rounded-full" />
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#181210]">
      {/* Header */}
      <header className="sticky top-0 z-40 glass-nav border-b border-[#4f453c]/30 px-5 pt-6 pb-4">
        <p className="text-[10px] uppercase tracking-widest text-[#e6c097] mb-1">Персонализация</p>
        <h1 className="font-['Noto_Serif'] text-3xl font-bold text-[#ede0dc]">Профиль</h1>
      </header>

      <main className="px-5 pb-32 space-y-8 pt-6">
        {/* Cuisines */}
        <section>
          <h2 className="font-['Noto_Serif'] text-xl text-[#ede0dc] mb-4">Любимые кухни</h2>
          <div className="flex flex-wrap gap-2">
            {CUISINE_OPTIONS.map(c => (
              <button
                key={c}
                onClick={() => toggleChip(cuisines, c, setCuisines)}
                className={`px-4 py-2 rounded-lg border text-sm font-medium transition-all active:scale-95 ${
                  cuisines.includes(c)
                    ? 'bg-[#2b1700]/60 border-[#e6c097]/60 text-[#e6c097]'
                    : 'bg-[#251e1c] border-[#4f453c]/50 text-[#d2c4b8] hover:border-[#e6c097]/30'
                }`}
              >
                {c}
              </button>
            ))}
          </div>
        </section>

        {/* Restrictions */}
        <section className="bg-[#201a18] rounded-xl p-5">
          <h2 className="font-['Noto_Serif'] text-xl text-[#ede0dc] mb-4">Ограничения</h2>
          <div className="flex flex-wrap gap-2">
            {RESTRICTION_OPTIONS.map(r => (
              <button
                key={r}
                onClick={() => toggleChip(restrictions, r, setRestrictions)}
                className={`px-4 py-2 rounded-lg border text-sm font-medium transition-all active:scale-95 ${
                  restrictions.includes(r)
                    ? 'bg-[#2b1700]/60 border-[#e6c097]/60 text-[#e6c097]'
                    : 'bg-[#251e1c] border-[#4f453c]/50 text-[#d2c4b8] hover:border-[#e6c097]/30'
                }`}
              >
                {r}
              </button>
            ))}
          </div>
        </section>

        {/* Interests */}
        {availableInterests.length > 0 && (
          <section>
            <h2 className="font-['Noto_Serif'] text-xl text-[#ede0dc] mb-2">Интересы</h2>
            <p className="text-[#9b8f83] text-sm mb-4">Выбери что интересно — будем рекомендовать подходящие события</p>
            <div className="flex flex-wrap gap-2">
              {availableInterests.map(i => (
                <button
                  key={i.key}
                  onClick={() => toggleChip(interests, i.key, setInterests)}
                  className={`flex items-center gap-2 px-4 py-2.5 rounded-lg border text-sm font-medium transition-all active:scale-95 ${
                    interests.includes(i.key)
                      ? 'bg-[#2b1700]/60 border-[#e6c097]/60 text-[#e6c097]'
                      : 'bg-[#251e1c] border-[#4f453c]/50 text-[#d2c4b8] hover:border-[#e6c097]/30'
                  }`}
                >
                  <span className="material-symbols-outlined" style={{ fontSize: 18 }}>{i.icon}</span>
                  {i.label}
                  <span className="text-xs opacity-50">{i.count}</span>
                </button>
              ))}
            </div>
          </section>
        )}

        {/* Budget */}
        <section>
          <h2 className="font-['Noto_Serif'] text-xl text-[#ede0dc] mb-4">Бюджет</h2>
          <div className="flex flex-wrap gap-2">
            {BUDGET_OPTIONS.map(b => (
              <button
                key={b.value}
                onClick={() => setBudget(b.value)}
                className={`px-4 py-2 rounded-lg border text-sm font-medium transition-all active:scale-95 ${
                  budget === b.value
                    ? 'bg-[#2b1700]/60 border-[#e6c097]/60 text-[#e6c097]'
                    : 'bg-[#251e1c] border-[#4f453c]/50 text-[#d2c4b8] hover:border-[#e6c097]/30'
                }`}
              >
                {b.label}
              </button>
            ))}
          </div>
        </section>

        {/* Addresses */}
        <section className="space-y-4">
          <h2 className="font-['Noto_Serif'] text-xl text-[#ede0dc]">Адреса</h2>
          <div>
            <label className="flex items-center gap-2 text-sm font-medium text-[#9b8f83] mb-2">
              <span className="material-symbols-outlined text-[#e6c097] text-base">home</span>
              Дом
            </label>
            <input
              type="text"
              value={homeAddress}
              onChange={e => setHomeAddress(e.target.value)}
              placeholder="ул. Ленина, 5"
              className="w-full py-3 px-4 rounded-xl bg-[#251e1c] border border-[#4f453c]/50 outline-none text-[#ede0dc] placeholder:text-[#9b8f83] focus:border-[#e6c097]/40 transition-colors"
            />
          </div>
          <div>
            <label className="flex items-center gap-2 text-sm font-medium text-[#9b8f83] mb-2">
              <span className="material-symbols-outlined text-[#e6c097] text-base">work</span>
              Работа
            </label>
            <input
              type="text"
              value={workAddress}
              onChange={e => setWorkAddress(e.target.value)}
              placeholder="Адмиралтейство, СПБ"
              className="w-full py-3 px-4 rounded-xl bg-[#251e1c] border border-[#4f453c]/50 outline-none text-[#ede0dc] placeholder:text-[#9b8f83] focus:border-[#e6c097]/40 transition-colors"
            />
          </div>
        </section>

        {/* Notes */}
        <section>
          <label className="flex items-center gap-2 text-sm font-medium text-[#9b8f83] mb-2">
            <span className="material-symbols-outlined text-[#e6c097] text-base">edit_note</span>
            Заметки
          </label>
          <textarea
            value={notes}
            onChange={e => setNotes(e.target.value)}
            placeholder="Доверяю ресторанам Новикова, не ем острое..."
            rows={3}
            className="w-full py-3 px-4 rounded-xl bg-[#251e1c] border border-[#4f453c]/50 outline-none text-[#ede0dc] placeholder:text-[#9b8f83] focus:border-[#e6c097]/40 transition-colors resize-none"
          />
        </section>

        {/* Save */}
        <div>
          <button
            onClick={handleSave}
            disabled={saving}
            className="w-full py-5 bg-[#e6c097] text-[#432b0e] rounded-xl font-bold text-lg shadow-[0_8px_32px_rgba(230,192,151,0.15)] active:scale-[0.98] transition-all disabled:opacity-50"
          >
            {saving ? 'Сохраняю...' : saved ? '✓ Сохранено' : 'Сохранить'}
          </button>
          {saveError && (
            <p className="text-[#ffb4a5] text-sm mt-3 text-center">{saveError}</p>
          )}
        </div>
      </main>
    </div>
  )
}
