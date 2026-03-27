export const venues = [
  {
    id: 1,
    name: 'Joly Woo',
    cuisine: 'Пан-азиатская',
    eta: '8 мин',
    avgCheck: '~650₽',
    badge: { label: 'Ваше место', confidence: 98, type: 'familiar' },
    whyFits: 'Рядом, быстро, без молочки',
    bullets: [
      '8 минут пешком от вас',
      'Можно уложиться в 35 минут',
      '4 блюда без молочки в меню',
      'Вы были здесь 6 раз за 2 месяца',
      'Высокий рейтинг у похожих пользователей',
    ],
    address: 'ул. Ленина, 42',
    phone: '+7 (833) 123-45-67',
    hours: 'До 22:00',
    risk: 'Соусы могут содержать молочные компоненты — уточните у официанта',
    menuOptions: [
      {
        name: 'Лёгкий белковый',
        total: 590,
        kcal: '480 ккал',
        protein: '32г белка',
        dishes: [
          { name: 'Пад Тай с курицей', price: 390 },
          { name: 'Мисо-суп', price: 200 },
        ],
      },
      {
        name: 'Более сытный',
        total: 830,
        kcal: '720 ккал',
        protein: '28г белка',
        dishes: [
          { name: 'Том Ям с креветками', price: 450 },
          { name: 'Рис с овощами', price: 180 },
          { name: 'Спринг-роллы', price: 200 },
        ],
      },
    ],
    extraDishes: [
      { name: 'Вок с тофу', price: 350, tag: 'веган' },
      { name: 'Фо Бо', price: 420, tag: null },
    ],
    photo: 'https://lh3.googleusercontent.com/aida-public/AB6AXuBmVlV91oqn7y5-qmHzYYHdZOVLQlxJLYcDX1o8tD9q4VTb96P2tIoHMd3WcVI8GqAYag6v4MBYbPrvQ3f9Yt7jOPUVjmMIBbyNEncDF5zcrA-UrLnUcYlEXMtk_vfwUpsZLRLSxHZv-W-G_foHEmjkuyjIwVOZqOIQ_8YcsJExQX6Mh9XYoR_LbgDt_Neg5jG-Tp728CGsVeig5_VCdyDlxY5DkKfdhAnEcYu13S-chVL2UBbg5-xAud9pgroSkl7PLW4X5OYcFQdW',
  },
  {
    id: 2,
    name: 'Хинкальная №1',
    cuisine: 'Грузинская',
    eta: '12 мин',
    avgCheck: '~700₽',
    badge: { label: 'Часто выбираете', confidence: 92, type: 'familiar' },
    whyFits: 'Проверенное место, сытно и недорого',
    menuOptions: [
      {
        name: 'Классика',
        total: 700,
        dishes: [
          { name: 'Хинкали с говядиной (3 шт)', price: 270 },
          { name: 'Хачапури по-аджарски', price: 430 },
        ],
      },
      {
        name: 'Лёгкий вариант',
        total: 520,
        dishes: [
          { name: 'Салат с орехами', price: 250 },
          { name: 'Хинкали с говядиной (3 шт)', price: 270 },
        ],
      },
    ],
    photo: null,
  },
  {
    id: 3,
    name: 'Сыроварня',
    cuisine: 'Европейская',
    eta: '15 мин',
    avgCheck: '~900₽',
    badge: { label: 'Новое для вас', confidence: 82, type: 'new' },
    whyFits: 'Похоже на ваши удачные выборы',
    menuOptions: [
      {
        name: 'Сырная тарелка',
        total: 850,
        dishes: [
          { name: 'Сырная тарелка', price: 550 },
          { name: 'Бокал вина', price: 300 },
        ],
      },
      {
        name: 'Основное блюдо',
        total: 920,
        dishes: [
          { name: 'Паста карбонара', price: 520 },
          { name: 'Салат Цезарь', price: 400 },
        ],
      },
    ],
    photo: null,
  },
]

export const quickScenarios = [
  'Быстро поесть',
  'До 1000 ₽',
  'Для встречи',
  'Без молочки',
  'Белковый обед',
  'Рядом 10 мин',
  'С собой',
]

export const clarifierOptions = {
  time: ['15 мин', '30 мин', '45+ мин'],
  budget: ['до 700₽', 'до 1000₽', 'до 1500₽', 'без лимита'],
  format: ['На месте', 'С собой', 'Доставка'],
  scenario: ['Быстро', 'Встреча', 'Спокойно', 'После тренировки'],
}

export const contextChips = ['35 мин', 'до 1000₽', 'без молочки']
