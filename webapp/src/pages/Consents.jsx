import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

const CONSENT_ITEMS = [
  {
    id: 'terms',
    label: 'Принимаю пользовательское соглашение',
    tag: '(обязательно)',
    tagColor: 'text-error',
    required: true,
    defaultChecked: true,
    desc: 'Мы используем их, чтобы сделать ваш опыт лучше и безопаснее.',
  },
  {
    id: 'personal_data',
    label: 'Соглашаюсь на обработку персональных данных',
    tag: '(обязательно)',
    tagColor: 'text-error',
    required: true,
    defaultChecked: true,
    desc: 'Что мы сохраняем: аллергии, пожелания, любимые заведения и то, что вы решили рассказать.',
  },
  {
    id: 'preferences',
    label: 'Разрешаю учитывать пожелания и ограничения',
    tag: '(рекомендуется)',
    tagColor: 'text-secondary',
    required: false,
    defaultChecked: true,
    desc: 'Это позволит подбирать точнее.',
  },
  {
    id: 'notifications',
    label: 'Получать рекомендации и обновления',
    tag: '(по желанию)',
    tagColor: 'text-on-surface-variant',
    required: false,
    defaultChecked: false,
    desc: 'Необязательно, но полезно.',
  },
]

export default function Consents() {
  const navigate = useNavigate()
  const [checked, setChecked] = useState(() => {
    const initial = {}
    CONSENT_ITEMS.forEach((item) => {
      initial[item.id] = item.defaultChecked
    })
    return initial
  })

  const toggle = (id) => {
    setChecked((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const requiredMet = CONSENT_ITEMS.filter((c) => c.required).every((c) => checked[c.id])

  const handleContinue = () => {
    if (!requiredMet) return
    localStorage.setItem('fc_consents', JSON.stringify(checked))
    navigate('/onboarding/preferences')
  }

  return (
    <div className="min-h-screen bg-surface flex flex-col">
      {/* Header */}
      <header className="flex justify-between items-center w-full px-6 py-4">
        <div className="w-10" />
        <h1 className="font-headline font-bold text-xl text-primary">Тур-де-Кафе</h1>
        <button
          onClick={() => navigate('/')}
          className="p-2 hover:bg-surface-container rounded-full transition-colors active:scale-95"
        >
          <span className="material-symbols-outlined text-on-surface-variant">close</span>
        </button>
      </header>

      <main className="flex-1 px-6 pt-8 max-w-md mx-auto w-full">
        <h2 className="font-headline text-2xl font-bold text-on-background mb-2">
          Ваши согласия
        </h2>
        <p className="text-on-surface-variant text-sm mb-8">
          Для работы сервиса нам нужны ваши разрешения
        </p>

        {/* Consent checkboxes */}
        <div className="space-y-3">
          {CONSENT_ITEMS.map((item) => (
            <button
              key={item.id}
              onClick={() => toggle(item.id)}
              className="w-full flex items-start gap-3 p-4 bg-surface-container rounded-[1rem] text-left transition-all active:scale-[0.98] hover:bg-surface-container-high"
            >
              {/* Custom checkbox */}
              <span
                className={`material-symbols-outlined text-2xl shrink-0 mt-0.5 transition-colors ${
                  checked[item.id] ? 'text-primary' : 'text-outline'
                }`}
              >
                {checked[item.id] ? 'check_circle' : 'radio_button_unchecked'}
              </span>

              {/* Label */}
              <div className="flex-1 min-w-0">
                <span className="text-on-surface text-sm font-medium leading-snug block">
                  {item.label}
                </span>
                <span className={`text-xs mt-0.5 block ${item.tagColor}`}>
                  {item.tag}
                </span>
                {item.desc && (
                  <span className="text-xs text-on-surface-variant mt-1 block">
                    {item.desc}
                  </span>
                )}
              </div>
            </button>
          ))}
        </div>
      </main>

      {/* Bottom action */}
      <div className="px-6 py-6 max-w-md mx-auto w-full">
        <button
          onClick={handleContinue}
          disabled={!requiredMet}
          className="w-full py-3.5 rounded-full bg-gradient-to-r from-primary to-primary-container text-on-primary font-semibold text-base transition-all active:scale-95 disabled:opacity-40 disabled:active:scale-100"
        >
          Продолжить
        </button>
      </div>
    </div>
  )
}
