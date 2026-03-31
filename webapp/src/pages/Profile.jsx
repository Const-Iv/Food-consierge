import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import BottomNav from '../components/BottomNav'

const dietOptions = ['Всеяден', 'Вегетарианец', 'Веган', 'Пескетарианец']
const goalOptions = ['Правильное питание', 'Похудение', 'Набор массы', 'Контроль КБЖУ']
const restrictionOptions = [
  'Без лактозы', 'Без глютена', 'Без орехов', 'Без морепродуктов',
  'Без свинины', 'Без острого', 'Без сырого мяса',
]

export default function Profile() {
  const navigate = useNavigate()
  const [diet, setDiet] = useState('Всеяден')
  const [goals, setGoals] = useState(new Set(['Правильное питание']))
  const [restrictions, setRestrictions] = useState(new Set())
  const [freeText, setFreeText] = useState('')
  const [saved, setSaved] = useState(false)

  const toggleSet = (setter, value) => {
    setter((prev) => {
      const next = new Set(prev)
      next.has(value) ? next.delete(value) : next.add(value)
      return next
    })
  }

  const handleSave = () => {
    setSaved(true)
    setTimeout(() => navigate('/'), 1500)
  }

  return (
    <div className="min-h-screen bg-surface pb-36">
      {/* Header */}
      <header className="bg-surface flex justify-between items-center w-full px-6 py-4 sticky top-0 z-50 shadow-[0_2px_8px_rgba(29,29,3,0.04)]">
        <button onClick={() => navigate(-1)} className="p-2 hover:bg-surface-container rounded-full transition-colors">
          <span className="material-symbols-outlined text-primary">arrow_back</span>
        </button>
        <h1 className="font-headline font-bold text-xl text-primary">Тур-де-Кафе</h1>
        <div className="w-10" />
      </header>

      <main className="px-6 pt-6 max-w-md mx-auto">
        {/* Hero */}
        <div className="mb-10">
          <span className="text-secondary font-semibold tracking-widest uppercase text-xs block mb-2">Мой профиль</span>
          <h2 className="font-headline text-4xl font-bold text-on-background leading-tight mb-3">
            Что запомнить о вас?
          </h2>
          <p className="text-on-surface-variant text-base leading-relaxed">
            Настройки помогут подбирать точнее — не придётся вводить одно и то же каждый раз.
          </p>
        </div>

        <div className="space-y-10">
          {/* Diet type */}
          <div>
            <h3 className="font-headline text-2xl text-on-surface mb-4">Основной рацион</h3>
            <div className="flex flex-wrap gap-2">
              {dietOptions.map((opt) => (
                <button
                  key={opt}
                  onClick={() => setDiet(opt)}
                  className={`px-5 py-3 rounded-full font-medium transition-all active:scale-95 text-sm ${
                    diet === opt
                      ? 'bg-primary text-on-primary shadow-md'
                      : 'bg-surface-container-low text-on-surface-variant hover:bg-surface-container'
                  }`}
                >
                  {opt}
                </button>
              ))}
            </div>
          </div>

          {/* Restrictions */}
          <div>
            <h3 className="font-headline text-2xl text-on-surface mb-4">Аллергии и ограничения</h3>
            <div className="flex flex-wrap gap-2">
              {restrictionOptions.map((opt) => (
                <button
                  key={opt}
                  onClick={() => toggleSet(setRestrictions, opt)}
                  className={`px-5 py-3 rounded-full font-medium transition-all active:scale-95 text-sm flex items-center gap-2 ${
                    restrictions.has(opt)
                      ? 'bg-error-container text-on-error-container'
                      : 'bg-surface-container-low text-on-surface-variant hover:bg-surface-container'
                  }`}
                >
                  {restrictions.has(opt) && <span className="material-symbols-outlined text-sm">block</span>}
                  {opt}
                </button>
              ))}
            </div>
          </div>

          {/* Goals */}
          <div>
            <h3 className="font-headline text-2xl text-on-surface mb-4">Цели питания</h3>
            <div className="flex flex-wrap gap-2">
              {goalOptions.map((opt) => (
                <button
                  key={opt}
                  onClick={() => toggleSet(setGoals, opt)}
                  className={`px-5 py-3 rounded-full font-medium transition-all active:scale-95 text-sm flex items-center gap-2 ${
                    goals.has(opt)
                      ? 'bg-secondary-container text-on-secondary-container'
                      : 'bg-surface-container-low text-on-surface-variant hover:bg-surface-container'
                  }`}
                >
                  {goals.has(opt) && <span className="material-symbols-outlined text-sm">check</span>}
                  {opt}
                </button>
              ))}
            </div>
          </div>

          {/* Free text */}
          <div>
            <h3 className="font-headline text-2xl text-on-surface mb-2">Свободный текст</h3>
            <p className="text-on-surface-variant text-sm mb-4">
              Напишите всё, что важно учитывать: любимые заведения, адрес работы, предпочтения.
            </p>
            <div className="bg-surface-container-low rounded-[1rem] p-1">
              <textarea
                value={freeText}
                onChange={(e) => setFreeText(e.target.value)}
                placeholder={'Например: "Работаю рядом с Адмиралтейством, не ем молочку и морепродукты, люблю рестораны Новикова"'}
                rows={4}
                className="w-full bg-transparent p-4 text-on-surface placeholder:text-on-surface-variant/40 resize-none outline-none text-sm leading-relaxed"
              />
            </div>
          </div>
        </div>
      </main>

      {/* Floating save button */}
      <div className="fixed bottom-24 left-0 right-0 px-6 z-40 max-w-md mx-auto">
        <button
          onClick={handleSave}
          className={`w-full py-5 font-bold rounded-[1.5rem] text-lg flex items-center justify-center gap-3 transition-all active:scale-95 ${
            saved
              ? 'bg-secondary-container text-on-secondary-container'
              : 'bg-gradient-to-r from-primary to-primary-container text-on-primary shadow-[0_8px_32px_rgba(159,64,45,0.3)]'
          }`}
        >
          {saved ? (
            <>
              <span className="material-symbols-outlined" style={{ fontVariationSettings: "'FILL' 1" }}>check_circle</span>
              Сохранено!
            </>
          ) : (
            <>
              <span>Сохранить профиль</span>
              <span className="material-symbols-outlined">save</span>
            </>
          )}
        </button>
      </div>

      <BottomNav />
    </div>
  )
}
