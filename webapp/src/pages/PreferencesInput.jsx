import { useNavigate } from 'react-router-dom'
import { useState } from 'react'

const HINT_CHIPS = [
  { icon: 'favorite', label: 'Любимые вкусы' },
  { icon: 'warning', label: 'Ограничения' },
  { icon: 'work', label: 'Локации' },
]

function parsePreferences(text) {
  const restrictions = []
  const preferences = []
  const locations = []
  const favorites = []
  const dislikes = []

  const sentences = text.split(/[.,;!\n]+/).map((s) => s.trim()).filter(Boolean)

  for (const sentence of sentences) {
    const lower = sentence.toLowerCase()

    if (
      /аллерги[яю]/.test(lower) ||
      /\bбез\b/.test(lower) ||
      /не (люблю|ем|ем|пью|переношу|ем)/.test(lower) ||
      /непереносимост/.test(lower)
    ) {
      restrictions.push(sentence)
    } else if (
      /не люблю|не нравится|ненавижу|плохой/.test(lower)
    ) {
      dislikes.push(sentence)
    } else if (
      /люблю|нравится|любимый|любимая|любимое/.test(lower)
    ) {
      favorites.push(sentence)
    } else if (
      /предпочита|обожаю|хочу|интересу/.test(lower)
    ) {
      preferences.push(sentence)
    } else if (
      /работаю|живу|офис|дом|район|улица|адрес|тц\s|тц$|молл|центр/i.test(lower) ||
      /рядом с/.test(lower)
    ) {
      locations.push(sentence)
    } else if (sentence.length > 3) {
      // Default to preferences for unclassified meaningful text
      preferences.push(sentence)
    }
  }

  return { restrictions, preferences, locations, favorites, dislikes }
}

export default function PreferencesInput() {
  const navigate = useNavigate()
  const [text, setText] = useState(
    () => localStorage.getItem('fc_preferences_raw') || ''
  )

  function handleSave() {
    const raw = text.trim()
    if (!raw) return

    localStorage.setItem('fc_preferences_raw', raw)

    const parsed = parsePreferences(raw)
    localStorage.setItem('fc_preferences_parsed', JSON.stringify(parsed))

    navigate('/onboarding/confirm')
  }

  return (
    <div className="min-h-screen bg-surface flex flex-col">
      {/* Progress bar */}
      <div className="h-1 bg-surface-container-highest">
        <div
          className="h-full bg-primary rounded-r-full transition-all"
          style={{ width: '75%' }}
        />
      </div>

      {/* Header */}
      <header className="flex items-center w-full px-6 py-4 sticky top-0 z-50 bg-surface shadow-[0_2px_8px_rgba(29,29,3,0.04)]">
        <button
          onClick={() => navigate(-1)}
          className="text-primary hover:opacity-80 transition-opacity active:scale-95"
        >
          <span className="material-symbols-outlined">arrow_back</span>
        </button>
        <h1 className="font-headline font-bold text-2xl tracking-tight text-primary mx-auto">
          Тур-де-Кафе
        </h1>
        {/* Spacer to center title */}
        <div className="w-10" />
      </header>

      {/* Content */}
      <main className="flex-1 px-6 pt-8 pb-8 flex flex-col">
        <h2 className="font-headline text-2xl font-bold text-on-surface leading-tight mb-2">
          Что вы хотите, чтобы я про вас запомнил?
        </h2>
        <p className="text-on-surface-variant text-sm leading-relaxed mb-6">
          Напишите в свободной форме: аллергии, пожелания, любимые заведения, адрес дома или работы и всё, что важно учитывать.
        </p>

        {/* Textarea */}
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={6}
          placeholder="Например: аллергия на орехи, работаю у ТЦ Jam Молл, не люблю суши, по вечерам предпочитаю тихие места..."
          className="w-full rounded-[1rem] bg-surface-container border-0 p-4 text-on-surface text-base leading-relaxed placeholder:text-on-surface-variant/50 focus:outline-none focus:ring-2 focus:ring-primary/30 resize-none"
        />

        {/* Hint chips */}
        <div className="flex flex-wrap gap-2 mt-4">
          {HINT_CHIPS.map((chip) => (
            <span
              key={chip.label}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-surface-container-highest text-on-surface-variant text-xs"
            >
              <span className="material-symbols-outlined text-[16px]">
                {chip.icon}
              </span>
              {chip.label}
            </span>
          ))}
        </div>

        {/* Spacer */}
        <div className="flex-1 min-h-8" />

        {/* Decorative gradient placeholder */}
        <div className="my-6 h-32 rounded-[1rem] bg-gradient-to-br from-primary-fixed/20 to-secondary-fixed/20 flex items-center justify-center">
          <span className="material-symbols-outlined text-[48px] text-on-surface/10">restaurant</span>
        </div>

        {/* CTA button */}
        <button
          onClick={handleSave}
          disabled={!text.trim()}
          className="w-full py-4 rounded-full bg-gradient-to-r from-primary to-primary-container text-on-primary font-semibold text-base shadow-md active:scale-95 transition-transform disabled:opacity-40 inline-flex items-center justify-center gap-2"
        >
          Сохранить и продолжить
          <span className="material-symbols-outlined text-[20px]">arrow_forward</span>
        </button>
      </main>
    </div>
  )
}
