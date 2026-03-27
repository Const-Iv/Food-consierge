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

const BUDGET_OPTIONS = [
  { label: 'До 500₽', value: 500 },
  { label: 'До 700₽', value: 700 },
  { label: 'До 1000₽', value: 1000 },
  { label: 'До 1500₽', value: 1500 },
  { label: 'До 2500₽', value: 2500 },
  { label: 'Без лимита', value: 0 },
]

interface ProfileData {
  cuisine_pref: string | null
  dietary_pref: string | null
  budget_pref: number | null
}

export default function Profile() {
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [cuisines, setCuisines] = useState<string[]>([])
  const [restrictions, setRestrictions] = useState<string[]>([])
  const [budget, setBudget] = useState<number>(0)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    getProfile()
      .then((data: ProfileData) => {
        try {
          if (data.cuisine_pref) setCuisines(JSON.parse(data.cuisine_pref))
        } catch { /* ignore */ }
        try {
          if (data.dietary_pref) setRestrictions(JSON.parse(data.dietary_pref))
        } catch { /* ignore */ }
        if (data.budget_pref) setBudget(data.budget_pref)
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  const toggleChip = (list: string[], item: string, setter: (v: string[]) => void) => {
    if (list.includes(item)) {
      setter(list.filter((x) => x !== item))
    } else {
      setter([...list, item])
    }
  }

  const handleSave = async () => {
    setSaving(true)
    setSaved(false)
    try {
      await updateProfile({
        preferred_cuisines: cuisines,
        restrictions,
        budget_max: budget || undefined,
      })
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
    } catch { /* ignore */ }
    setSaving(false)
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin w-8 h-8 border-4 border-[var(--terracotta)] border-t-transparent rounded-full" />
      </div>
    )
  }

  return (
    <div className="p-4 pb-24">
      <h1 className="text-xl font-bold mb-6">Профиль</h1>

      {/* Cuisines */}
      <section className="mb-6">
        <h2 className="font-medium mb-3">Любимые кухни</h2>
        <div className="flex flex-wrap gap-2">
          {CUISINE_OPTIONS.map((c) => (
            <button
              key={c}
              onClick={() => toggleChip(cuisines, c, setCuisines)}
              className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${
                cuisines.includes(c)
                  ? 'bg-[var(--terracotta)] text-white border-[var(--terracotta)]'
                  : 'bg-white border-gray-300 text-gray-700'
              }`}
            >
              {c}
            </button>
          ))}
        </div>
      </section>

      {/* Restrictions */}
      <section className="mb-6">
        <h2 className="font-medium mb-3">Ограничения</h2>
        <div className="flex flex-wrap gap-2">
          {RESTRICTION_OPTIONS.map((r) => (
            <button
              key={r}
              onClick={() => toggleChip(restrictions, r, setRestrictions)}
              className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${
                restrictions.includes(r)
                  ? 'bg-[var(--terracotta)] text-white border-[var(--terracotta)]'
                  : 'bg-white border-gray-300 text-gray-700'
              }`}
            >
              {r}
            </button>
          ))}
        </div>
      </section>

      {/* Budget */}
      <section className="mb-6">
        <h2 className="font-medium mb-3">Бюджет на человека</h2>
        <div className="flex flex-wrap gap-2">
          {BUDGET_OPTIONS.map((b) => (
            <button
              key={b.value}
              onClick={() => setBudget(b.value)}
              className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${
                budget === b.value
                  ? 'bg-[var(--terracotta)] text-white border-[var(--terracotta)]'
                  : 'bg-white border-gray-300 text-gray-700'
              }`}
            >
              {b.label}
            </button>
          ))}
        </div>
      </section>

      {/* Save */}
      <button
        onClick={handleSave}
        disabled={saving}
        className="w-full bg-[var(--terracotta)] text-white py-3 rounded-lg font-medium disabled:opacity-50"
      >
        {saving ? 'Сохраняю...' : saved ? 'Сохранено!' : 'Сохранить'}
      </button>
    </div>
  )
}
