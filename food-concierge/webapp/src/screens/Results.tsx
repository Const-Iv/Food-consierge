interface ResultsProps {
  responseText: string
  venuesCount: number
  onBack: () => void
}

export default function Results({ responseText, venuesCount, onBack }: ResultsProps) {
  return (
    <div className="p-4">
      <button onClick={onBack} className="text-[#9f402d] mb-4">&larr; Назад</button>
      <h2 className="text-lg font-bold mb-2">
        {venuesCount >= 3 ? 'Подходящие варианты' : `Нашёл ${venuesCount} вариантов`}
      </h2>
      <div className="bg-white rounded-lg shadow p-4 whitespace-pre-wrap text-sm leading-relaxed">
        {responseText}
      </div>
      {venuesCount < 3 && (
        <p className="text-sm text-gray-500 mt-4">Для большего выбора попробуй другой запрос</p>
      )}
    </div>
  )
}
