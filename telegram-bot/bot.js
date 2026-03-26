import { Bot, InlineKeyboard, Keyboard } from 'grammy';
import { createClient } from '@supabase/supabase-js';
import dotenv from 'dotenv';

dotenv.config();

const bot = new Bot(process.env.TELEGRAM_BOT_TOKEN);
const supabase = createClient(
  process.env.VITE_SUPABASE_URL,
  process.env.VITE_SUPABASE_ANON_KEY
);

const userSessions = new Map();

bot.command('start', async (ctx) => {
  const telegramId = ctx.from.id;

  const { data: existingUser } = await supabase
    .from('users')
    .select('*')
    .eq('telegram_id', telegramId)
    .single();

  if (existingUser) {
    await ctx.reply(
      '🍽️ С возвращением в Food Concierge!\n\n' +
      'Я помогу вам быстро выбрать, где поесть сейчас.\n\n' +
      'Используйте /find чтобы найти место для еды.',
      {
        reply_markup: new Keyboard()
          .text('🔍 Найти место')
          .text('⚙️ Настройки')
          .row()
          .text('📊 Профиль')
          .text('❓ Помощь')
          .resized()
      }
    );
  } else {
    await ctx.reply(
      '🍽️ Добро пожаловать в Food Concierge!\n\n' +
      'Я — ваш персональный помощник в выборе еды вне дома.\n\n' +
      '✨ Что я умею:\n' +
      '• Подбираю 3-4 подходящих места\n' +
      '• Учитываю ваши ограничения и предпочтения\n' +
      '• Предлагаю готовые варианты заказа\n' +
      '• Учитываю расстояние и бюджет\n\n' +
      'Давайте настроим ваш профиль!',
      {
        reply_markup: new InlineKeyboard()
          .text('Начать настройку', 'start_onboarding')
      }
    );
  }
});

bot.callbackQuery('start_onboarding', async (ctx) => {
  await ctx.answerCallbackQuery();

  userSessions.set(ctx.from.id, { step: 'city' });

  await ctx.editMessageText(
    '📍 В каком городе вы обычно едите?',
    {
      reply_markup: new InlineKeyboard()
        .text('Москва', 'city_moscow')
        .row()
        .text('Другой город', 'city_other')
    }
  );
});

bot.callbackQuery(/^city_(.+)$/, async (ctx) => {
  await ctx.answerCallbackQuery();
  const city = ctx.match[1];

  const session = userSessions.get(ctx.from.id) || {};
  session.city = city;
  session.step = 'restrictions';
  userSessions.set(ctx.from.id, session);

  await ctx.editMessageText(
    '🥗 Есть ли у вас ограничения по еде?\n\n' +
    'Выберите все подходящие варианты:',
    {
      reply_markup: new InlineKeyboard()
        .text('Без молочки', 'restriction_dairy_free')
        .text('Без глютена', 'restriction_gluten_free')
        .row()
        .text('Вегетарианское', 'restriction_vegetarian')
        .text('Веганское', 'restriction_vegan')
        .row()
        .text('Нет ограничений', 'no_restrictions')
    }
  );
});

bot.callbackQuery(/^restriction_(.+)$/, async (ctx) => {
  await ctx.answerCallbackQuery('Выбрано!');
  const restriction = ctx.match[1];

  const session = userSessions.get(ctx.from.id) || {};
  if (!session.restrictions) {
    session.restrictions = [];
  }

  if (!session.restrictions.includes(restriction)) {
    session.restrictions.push(restriction);
  }

  userSessions.set(ctx.from.id, session);
});

bot.callbackQuery('no_restrictions', async (ctx) => {
  await ctx.answerCallbackQuery();

  const session = userSessions.get(ctx.from.id) || {};
  session.restrictions = [];
  session.step = 'cuisines';
  userSessions.set(ctx.from.id, session);

  await ctx.editMessageText(
    '🍜 Что вам обычно нравится?\n\n' +
    'Выберите до 3 любимых кухонь:',
    {
      reply_markup: new InlineKeyboard()
        .text('Азиатская', 'cuisine_asian')
        .text('Европейская', 'cuisine_european')
        .row()
        .text('Итальянская', 'cuisine_italian')
        .text('Кафе', 'cuisine_cafe')
        .row()
        .text('ЗОЖ / боулы', 'cuisine_healthy')
        .text('Мясо / гриль', 'cuisine_meat')
        .row()
        .text('Готово', 'cuisines_done')
    }
  );
});

bot.callbackQuery(/^cuisine_(.+)$/, async (ctx) => {
  await ctx.answerCallbackQuery('Добавлено!');
  const cuisine = ctx.match[1];

  const session = userSessions.get(ctx.from.id) || {};
  if (!session.cuisines) {
    session.cuisines = [];
  }

  if (session.cuisines.length < 3 && !session.cuisines.includes(cuisine)) {
    session.cuisines.push(cuisine);
  }

  userSessions.set(ctx.from.id, session);
});

bot.callbackQuery('cuisines_done', async (ctx) => {
  await ctx.answerCallbackQuery();

  const session = userSessions.get(ctx.from.id) || {};
  session.step = 'budget';
  userSessions.set(ctx.from.id, session);

  await ctx.editMessageText(
    '💰 Какой чек вам обычно ок?',
    {
      reply_markup: new InlineKeyboard()
        .text('до 500 ₽', 'budget_500')
        .row()
        .text('500-1000 ₽', 'budget_1000')
        .row()
        .text('1000-1500 ₽', 'budget_1500')
        .row()
        .text('1500+ ₽', 'budget_2000')
    }
  );
});

bot.callbackQuery(/^budget_(.+)$/, async (ctx) => {
  await ctx.answerCallbackQuery();
  const budget = parseInt(ctx.match[1]);

  const session = userSessions.get(ctx.from.id) || {};
  session.budget = budget;
  session.step = 'complete';

  await saveUserProfile(ctx.from, session);

  userSessions.delete(ctx.from.id);

  await ctx.editMessageText(
    '✅ Отлично! Ваш профиль настроен.\n\n' +
    'Теперь я смогу подбирать места именно для вас.\n\n' +
    'Используйте /find чтобы найти место для еды.'
  );

  await ctx.reply(
    'Что бы вы хотели сделать?',
    {
      reply_markup: new Keyboard()
        .text('🔍 Найти место')
        .text('⚙️ Настройки')
        .row()
        .text('📊 Профиль')
        .text('❓ Помощь')
        .resized()
    }
  );
});

bot.command('find', async (ctx) => {
  await ctx.reply(
    '🔍 Ищу подходящие места...',
    {
      reply_markup: { remove_keyboard: true }
    }
  );

  const telegramId = ctx.from.id;

  const { data: user } = await supabase
    .from('users')
    .select('*')
    .eq('telegram_id', telegramId)
    .single();

  if (!user) {
    await ctx.reply('Сначала настройте профиль с помощью /start');
    return;
  }

  const { data: venues } = await supabase
    .from('venues')
    .select('*')
    .eq('status', 'active')
    .eq('city_id', user.city_id || 'moscow')
    .limit(3);

  if (!venues || venues.length === 0) {
    await ctx.reply('К сожалению, не нашел подходящих мест. Попробуйте изменить настройки.');
    return;
  }

  await ctx.reply(
    `✨ Нашел ${venues.length} подходящих варианта:\n\n` +
    venues.map((v, i) =>
      `${i + 1}. ${v.name}\n` +
      `   📍 ${v.address_text || 'Адрес уточняется'}\n` +
      `   💰 ~${v.avg_check_rub} ₽\n` +
      `   ⏱️ 8-10 минут`
    ).join('\n\n'),
    {
      reply_markup: new Keyboard()
        .text('🔍 Найти еще')
        .text('⚙️ Настройки')
        .row()
        .text('📊 Профиль')
        .text('❓ Помощь')
        .resized()
    }
  );
});

bot.hears('🔍 Найти место', (ctx) => ctx.reply('Используйте /find для поиска мест'));
bot.hears('⚙️ Настройки', (ctx) => ctx.reply('Настройки профиля. Используйте /start для повторной настройки.'));
bot.hears('📊 Профиль', async (ctx) => {
  const { data: user } = await supabase
    .from('users')
    .select('*')
    .eq('telegram_id', ctx.from.id)
    .single();

  if (user) {
    await ctx.reply(
      '👤 Ваш профиль:\n\n' +
      `📍 Город: ${user.city_id === 'moscow' ? 'Москва' : user.city_id}\n` +
      `✅ Профиль настроен`
    );
  } else {
    await ctx.reply('Профиль не настроен. Используйте /start');
  }
});

bot.hears('❓ Помощь', (ctx) => {
  ctx.reply(
    '❓ Помощь:\n\n' +
    '/start - Начать или настроить профиль\n' +
    '/find - Найти подходящие места\n\n' +
    'Я помогаю быстро выбрать, где поесть, учитывая:\n' +
    '• Ваше местоположение\n' +
    '• Ограничения и предпочтения\n' +
    '• Бюджет\n' +
    '• Готовые варианты заказа'
  );
});

async function saveUserProfile(telegramUser, session) {
  try {
    const { data: authUser, error: authError } = await supabase.auth.signUp({
      email: `telegram_${telegramUser.id}@foodconcierge.local`,
      password: Math.random().toString(36).slice(-16),
    });

    if (authError) throw authError;

    const { error: userError } = await supabase
      .from('users')
      .insert([
        {
          id: authUser.user.id,
          telegram_id: telegramUser.id,
          city_id: session.city,
          onboarding_completed: true,
        },
      ]);

    if (userError) throw userError;

    const restrictions = {};
    if (session.restrictions) {
      session.restrictions.forEach((r) => {
        restrictions[r] = true;
      });
    }

    await supabase.from('user_restriction_profiles').insert([
      {
        user_id: authUser.user.id,
        ...restrictions,
      },
    ]);

    await supabase.from('user_preference_profiles').insert([
      {
        user_id: authUser.user.id,
        budget_max_rub: session.budget || 1000,
        preferred_cuisines: session.cuisines || [],
      },
    ]);

    console.log('User profile saved:', telegramUser.id);
  } catch (error) {
    console.error('Error saving user profile:', error);
  }
}

bot.start();
console.log('🤖 Food Concierge Telegram Bot started!');
