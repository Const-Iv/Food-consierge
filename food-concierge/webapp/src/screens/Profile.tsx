import { useEffect, useState } from 'react'
import { getProfile, updateProfile } from '../api/client'

const CUISINE_OPTIONS = [
  'Русская', 'Итальянская', 'Японская', 'Грузинская', 'Узбекская',
  'Китайская', 'Корейская', 'Мексиканская', 'Индийская', 'Тайская',
  'Французская', 'Американская', 'Вьетнамская',
]

const RESTRICTION_OPTIONS = [
  'Без глютена', 'Без лактозы', 'Вегетарианское', 'Веганское',
  'Без орехов', 'Халяль', 'Кошерное', 'Без сахара',
]

export default function Profile() {
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [saveError, setSaveError] = useState('')

  const [cuisines, setCuisines] = useState<string[]>([])
  const [restrictions, setRestrictions] = useState<string[]>([])
  const [homeAddress, setHomeAddress] = useState('')
  const [workAddress, setWorkAddress] = useState('')
  const [notes, setNotes] = useState('')

  useEffect(() => {
    getProfile()
      .then(data => {
        setCuisines(data.preferred_cuisines ?? [])
        setRestrictions(data.restrictions ?? [])
        setHomeAddress(data.home_address ?? '')
        setWorkAddress(data.work_address ?? '')
        setNotes(data.profile_notes ?? '')
      })
      .catch(() => {})
      .finally(() => setLoading(false))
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
      <div className="flex items-center justify-center min-h-screen bg-[#180F0B]">
        <div className="animate-spin w-8 h-8 border-2 border-[#C0392B] border-t-transparent rounded-full" />
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#180F0B]">
      {/* Header */}
      <header className="sticky top-0 z-40 bg-[#201612]/80 backdrop-blur-xl border-b border-white/5 px-5 pt-6 pb-4">
        <p className="text-[10px] uppercase tracking-widest text-[#C0392B] mb-1">Персонализация</p>
        <h1 className="font-['Manrope'] text-3xl font-bold text-white">Профиль</h1>
      </header>

      <main className="px-5 pb-24 space-y-8 pt-6">
        {/* Cuisines */}
        <section>
          <h2 className="font-['Manrope'] text-xl text-white mb-4">Любимые кухни</h2>
          <div className="flex flex-wrap gap-2">
            {CUISINE_OPTIONS.map(c => (
              <button
                key={c}
                onClick={() => toggleChip(cuisines, c, setCuisines)}
                className={`px-4 py-2 rounded-lg border text-sm font-medium transition-all active:scale-95 ${
                  cuisines.includes(c)
                    ? 'bg-[#C0392B]/10 border-[#C0392B]/60 text-[#C0392B]'
                    : 'bg-[#201f1f] border-[#262626] text-[#ababab] hover:border-[#C0392B]/30'
                }`}
              >
                {c}
              </button>
            ))}
          </div>
        </section>

        {/* Restrictions */}
        <section className="bg-[#1a1210] rounded-xl p-5">
          <h2 className="font-['Manrope'] text-xl text-white mb-4">Ограничения</h2>
          <div className="flex flex-wrap gap-2">
            {RESTRICTION_OPTIONS.map(r => (
              <button
                key={r}
                onClick={() => toggleChip(restrictions, r, setRestrictions)}
                className={`px-4 py-2 rounded-lg border text-sm font-medium transition-all active:scale-95 ${
                  restrictions.includes(r)
                    ? 'bg-[#C0392B]/10 border-[#C0392B]/60 text-[#C0392B]'
                    : 'bg-[#201f1f] border-[#262626] text-[#ababab] hover:border-[#C0392B]/30'
                }`}
              >
                {r}
              </button>
            ))}
          </div>
        </section>


        {/* Addresses */}
        <section className="space-y-4">
          <h2 className="font-['Manrope'] text-xl text-white">Адреса</h2>
          <div>
            <label className="flex items-center gap-2 text-sm font-medium text-[#ababab] mb-2">
              <span className="material-symbols-outlined text-[#C0392B] text-base">home</span>
              Дом
            </label>
            <input
              type="text"
              value={homeAddress}
              onChange={e => setHomeAddress(e.target.value)}
              placeholder="ул. Ленина, 5"
              className="w-full py-3 px-4 rounded-xl bg-[#262626] border border-transparent outline-none text-white placeholder:text-[#ababab] focus:border-[#C0392B]/30 transition-colors"
            />
          </div>
          <div>
            <label className="flex items-center gap-2 text-sm font-medium text-[#ababab] mb-2">
              <span className="material-symbols-outlined text-[#C0392B] text-base">work</span>
              Работа
            </label>
            <input
              type="text"
              value={workAddress}
              onChange={e => setWorkAddress(e.target.value)}
              placeholder="Адмиралтейство, СПБ"
              className="w-full py-3 px-4 rounded-xl bg-[#262626] border border-transparent outline-none text-white placeholder:text-[#ababab] focus:border-[#C0392B]/30 transition-colors"
            />
          </div>
        </section>

        {/* Notes */}
        <section>
          <label className="flex items-center gap-2 text-sm font-medium text-[#ababab] mb-2">
            <span className="material-symbols-outlined text-[#C0392B] text-base">edit_note</span>
            Заметки
          </label>
          <textarea
            value={notes}
            onChange={e => setNotes(e.target.value)}
            placeholder="Доверяю ресторанам Новикова, не ем острое..."
            rows={3}
            className="w-full py-3 px-4 rounded-xl bg-[#262626] border border-transparent outline-none text-white placeholder:text-[#ababab] focus:border-[#C0392B]/30 transition-colors resize-none"
          />
        </section>

        {/* Save */}
        <div>
          <button
            onClick={handleSave}
            disabled={saving}
            className="w-full py-5 bg-gradient-to-b from-[#9B2335] to-[#6B1015] text-white rounded-full font-bold text-lg shadow-[0_8px_32px_rgba(192,57,43,0.2)] active:scale-[0.98] transition-all disabled:opacity-50"
          >
            {saving ? 'Сохраняю...' : saved ? '✓ Сохранено' : 'Сохранить'}
          </button>
          {saveError && (
            <p className="text-red-400 text-sm mt-3 text-center">{saveError}</p>
          )}
        </div>
      </main>
    </div>
  )
}
