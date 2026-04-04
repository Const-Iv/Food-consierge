import { useNavigate } from 'react-router-dom'

const VALUE_PROPS = [
  {
    icon: 'psychology',
    title: 'Память о вас',
    desc: 'Не придётся вводить одно и то же',
  },
  {
    icon: 'target',
    title: 'Точные рекомендации',
    desc: 'Подбор с учётом ваших предпочтений',
  },
  {
    icon: 'speed',
    title: 'Быстрее результат',
    desc: 'Меньше вопросов — больше ответов',
  },
]

export default function SaveSettings() {
  const navigate = useNavigate()

  return (
    <div className="min-h-screen bg-surface flex flex-col">
      {/* Header */}
      <header className="flex justify-between items-center px-6 py-4">
        <button
          onClick={() => navigate(-1)}
          className="p-2 hover:bg-surface-container transition-colors rounded-full"
        >
          <span className="material-symbols-outlined text-on-surface">arrow_back</span>
        </button>
        <h1 className="font-headline font-bold text-2xl tracking-tight text-primary">
          Тур-де-Кафе
        </h1>
        <div className="w-10" />
      </header>

      {/* Hero gradient placeholder */}
      <div className="mx-4 h-40 rounded-[1rem] overflow-hidden shadow-[0_8px_32px_rgba(29,29,3,0.04)]">
        <div className="w-full h-full bg-gradient-to-br from-[#2d1810] via-[#9f402d] to-[#795900]" />
      </div>

      {/* Content */}
      <main className="px-6 pt-6 pb-8 max-w-md mx-auto flex-1 flex flex-col">
        <h2 className="font-headline text-2xl font-bold text-on-background leading-tight mb-2 text-center">
          Сохранить ваши настройки?
        </h2>
        <p className="text-on-surface-variant text-sm leading-relaxed mb-6 text-center">
          Персональные рекомендации станут ещё точнее
        </p>

        {/* Bento grid */}
        <div className="grid grid-cols-2 gap-3 mb-8">
          {VALUE_PROPS.map((prop, i) => (
            <div
              key={prop.icon}
              className={`rounded-[1rem] bg-[#fefccf]/80 backdrop-blur-xl p-4 shadow-[0_8px_32px_rgba(29,29,3,0.04)] ${
                i === 2 ? 'col-span-2' : ''
              }`}
            >
              <span className="material-symbols-outlined text-primary text-3xl mb-2 block">
                {prop.icon}
              </span>
              <h3 className="font-headline font-semibold text-on-background text-sm mb-1">
                {prop.title}
              </h3>
              <p className="text-on-surface-variant text-xs leading-relaxed">
                {prop.desc}
              </p>
            </div>
          ))}
        </div>

        {/* Spacer */}
        <div className="flex-1" />

        {/* CTA buttons */}
        <div className="flex flex-col gap-3">
          <button
            onClick={() => navigate('/onboarding/login')}
            className="w-full py-3.5 rounded-full bg-gradient-to-r from-primary to-primary-container text-on-primary font-semibold text-base shadow-md active:scale-95 transition-transform"
          >
            Сохранить мои настройки
          </button>
          <button
            onClick={() => navigate('/')}
            className="w-full py-3.5 rounded-full border-2 border-primary text-primary font-semibold text-base active:scale-95 transition-transform"
          >
            Позже
          </button>
        </div>
      </main>
    </div>
  )
}
