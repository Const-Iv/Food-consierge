import { useNavigate } from 'react-router-dom'
import { useState, useEffect } from 'react'

const EMPTY_PARSED = { restrictions: [], preferences: [], locations: [], favorites: [], dislikes: [] }

function ChipSection({ title, icon, items, colorClass, placeholder }) {
  return (
    <div className="mb-6">
      <h3 className="font-headline text-base font-semibold text-on-surface mb-3 flex items-center gap-2">
        <span className="material-symbols-outlined text-[20px]">{icon}</span>
        {title}
      </h3>
      {items.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {items.map((item, i) => (
            <span
              key={i}
              className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-full text-sm ${colorClass}`}
            >
              {item}
            </span>
          ))}
        </div>
      ) : (
        <p className="text-on-surface-variant text-sm italic">{placeholder}</p>
      )}
    </div>
  )
}

export default function ProfileConfirmation() {
  const navigate = useNavigate()
  const [parsed, setParsed] = useState(EMPTY_PARSED)

  useEffect(() => {
    try {
      const raw = localStorage.getItem('fc_preferences_parsed')
      if (raw) {
        setParsed({ ...EMPTY_PARSED, ...JSON.parse(raw) })
      }
    } catch {
      // ignore malformed data
    }
  }, [])

  function handleConfirm() {
    localStorage.setItem('fc_onboarded', 'true')
    navigate('/')
  }

  return (
    <div className="min-h-screen bg-surface flex flex-col">
      {/* Header */}
      <header className="flex items-center w-full px-6 py-4 sticky top-0 z-50 bg-surface shadow-[0_2px_8px_rgba(29,29,3,0.04)]">
        {/* Spacer */}
        <div className="w-10" />
        <h1 className="font-headline font-bold text-2xl tracking-tight text-primary mx-auto">
          Тур-де-Кафе
        </h1>
        <button
          onClick={() => navigate('/')}
          className="text-on-surface-variant hover:opacity-80 transition-opacity active:scale-95"
        >
          <span className="material-symbols-outlined">close</span>
        </button>
      </header>

      {/* Content */}
      <main className="flex-1 px-6 pt-8 pb-8 flex flex-col">
        <h2 className="font-headline text-2xl font-bold text-on-surface leading-tight mb-2">
          Вот что я запомнил о вас
        </h2>
        <p className="text-on-surface-variant text-sm leading-relaxed mb-8">
          Проверьте ваши предпочтения, чтобы рекомендации были максимально точными.
        </p>

        {/* Sections */}
        <div className="w-full bg-surface-container rounded-[1rem] p-6 shadow-[0_4px_24px_rgba(29,29,3,0.06)]">
          <ChipSection
            title="Ограничения"
            icon="block"
            items={parsed.restrictions}
            colorClass="bg-error-container text-on-error-container"
            placeholder="Не указано"
          />

          <ChipSection
            title="Предпочтения"
            icon="favorite"
            items={parsed.preferences}
            colorClass="bg-secondary-container text-on-secondary-container"
            placeholder="Не указано"
          />

          <ChipSection
            title="Гео"
            icon="location_on"
            items={parsed.locations}
            colorClass="bg-surface-container-highest text-on-surface"
            placeholder="Не указано"
          />

          <div className="grid grid-cols-2 gap-4">
            <ChipSection
              title="Любимые места"
              icon="verified"
              items={parsed.favorites}
              colorClass="bg-secondary-container text-on-secondary-container"
              placeholder="Не указано"
            />

            <ChipSection
              title="Нелюбимые места"
              icon="cancel"
              items={parsed.dislikes}
              colorClass="bg-error-container text-on-error-container"
              placeholder="Не указано"
            />
          </div>
        </div>

        {/* Spacer */}
        <div className="flex-1 min-h-8" />

        {/* Decorative gradient placeholder */}
        <div className="my-6 h-32 rounded-[1rem] bg-gradient-to-br from-primary-fixed/20 to-secondary-fixed/20 flex items-center justify-center">
          <span className="material-symbols-outlined text-[48px] text-on-surface/10">restaurant</span>
        </div>

        {/* Buttons */}
        <div className="flex flex-col gap-3">
          <button
            onClick={handleConfirm}
            className="w-full py-4 rounded-full bg-gradient-to-r from-primary to-primary-container text-on-primary font-semibold text-base shadow-md active:scale-95 transition-transform"
          >
            Всё верно
          </button>
          <button
            onClick={() => navigate('/onboarding/preferences')}
            className="w-full py-3 text-primary font-medium text-sm uppercase tracking-widest hover:opacity-80 transition-opacity active:scale-95"
          >
            Отредактировать
          </button>
        </div>
      </main>
    </div>
  )
}
