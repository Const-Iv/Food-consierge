import { stitch } from "@google/stitch-sdk";
import { writeFileSync, mkdirSync } from "fs";

import { requireEnv } from "./require_env.mjs";

process.env.STITCH_API_KEY = requireEnv("STITCH_API_KEY");

const DESIGN_CONTEXT = `
DESIGN SYSTEM — Food Concierge "The Culinary Curator":
- Primary: Terracotta #9f402d (appetite-stimulating actions, CTAs)
- Secondary: Deep Amber #795900 (confidence badges, quality markers)
- Secondary Container: #ffbf00 (confidence chips)
- Surface: Cream #fefccf (warm organic background)
- Surface Container Low: #f8f6c9 (cards)
- On-Background: #1d1d03 (NOT pure black!)
- Error Container: #ffdad6 (risk indicators)
- Typography: Noto Serif 700 for headlines, Inter 400-700 for body
- NO 1px borders — use background color shifts only
- Rounded corners: 16px cards, 32px hero containers, 9999px chips/buttons
- Glassmorphism for floating elements (80% opacity + 20px backdrop-blur)
- Shadows: #1d1d03 at 6% opacity, 32px blur, 8px Y-offset
- Warm, editorial feel like a private sommelier — NOT clinical app UI
- Russian language, Kirov city context
- Mobile-first (375px width)
`;

const screens = [
  {
    name: "01-home",
    prompt: `${DESIGN_CONTEXT}

Design the HOME SCREEN of a Food Concierge mobile web app.

HEADER:
- Left: location icon + "Кирс, центр · 13:00" in muted text
- Right: settings gear icon in terracotta
- Center-right: app name "Food Concierge" in Noto Serif terracotta

HERO SECTION:
- Large headline in Noto Serif: "Где сегодня поесть?"
- Subtitle: "Подберём место и блюда под ваш запрос за минуту"

QUICK SCENARIO CHIPS (horizontally scrollable, 2 rows):
Row 1: "Быстро поесть", "До 1000 ₽", "Для встречи", "Без молочки"
Row 2: "Белковый обед", "Рядом 10 мин", "Безопасный вариант", "С собой"
Chips: cream background, terracotta text, rounded-full, no borders

CONTEXT LINE (subtle, muted):
"Сейчас: 35 минут · рядом с офисом · без молочки"

MAIN CTA BUTTON:
Large terracotta rounded-full button: "Подобрать место"
Gradient from #9f402d to #e2725b

SECONDARY LINKS (small, muted):
"Изменить предпочтения" · "Настроить ограничения"

BOTTOM NAV (3 tabs, glassmorphism floating bar with 3rem top radius):
- "Подобрать" (active, filled terracotta pill)
- "История" (muted)
- "Профиль" (muted)
Material Symbols Outlined icons: home, history, person
`
  },
  {
    name: "02-clarifier",
    prompt: `${DESIGN_CONTEXT}

Design the QUICK CLARIFIER screen — a step-by-step quick selection flow (NOT a form).

HEADER: back arrow + "Уточним запрос" in Noto Serif

Show this as a SINGLE SCREEN with 4 compact question blocks stacked vertically:

BLOCK 1 — "Сколько есть времени?"
Pill-shaped option chips in a row: "15 мин" · "30 мин" · "45+ мин"
"30 мин" is selected (terracotta fill, white text)

BLOCK 2 — "Бюджет"
Pill chips: "до 700 ₽" · "до 1000 ₽" · "до 1500 ₽" · "без лимита"
"до 1000 ₽" is selected

BLOCK 3 — "Формат"
Pill chips with small icons: "🍽 На месте" · "📦 С собой" · "🚗 Доставка"
"На месте" selected

BLOCK 4 — "Сценарий"
Pill chips: "Быстро" · "Встреча" · "Спокойно поесть" · "После тренировки" · "Безопасный"
"Быстро" selected

BOTTOM: Large terracotta CTA button "Найти варианты →"

Each block has the question as a label-md heading in muted color above the chips.
Spacing between blocks: comfortable, not cramped.
Background: cream #fefccf
NO bottom nav on this screen.
`
  },
  {
    name: "03-results",
    prompt: `${DESIGN_CONTEXT}

Design the RESULTS screen showing 3 restaurant recommendation cards.

HEADER:
"3 подходящих варианта рядом" — headline-md Noto Serif
"2 надёжных + 1 новое место" — subtitle muted

CONTEXT CHIPS (small, amber-tinted):
"35 мин" · "до 1000 ₽" · "без молочки" · "рядом"

CARD 1 — "Joly Woo" (FAMILIAR):
- Food photo header (pan-asian noodles, 192px height)
- Badge top-left: amber chip "Ваше место · 98%" with verified icon
- Name: "Joly Woo" large Noto Serif
- Subtitle: "Пан-азиатская · 8 мин · ~650 ₽"
- Why-block (italic, muted bg): "Рядом, быстро, есть блюда без молочки"
- Bullets: "8 мин пешком" · "уложитесь в 35 мин" · "4 блюда без молочки" · "были 6 раз"
- Menu Option A: "Лёгкий белковый — 590 ₽" (Пад Тай с курицей, Мисо-суп)
- Menu Option B: "Более сытный — 830 ₽" (Том Ям, Рис с овощами, Спринг-роллы)
- Risk: "Соусы уточните у официанта" — small muted
- CTA: terracotta button "Маршрут" + outline button "Позвонить"

CARD 2 — "Хинкальная" (FAMILIAR):
- Badge: amber "Часто выбираете · 92%"
- "Хинкальная №1" · "Грузинская · 12 мин · ~700 ₽"
- Menu options with Georgian dishes
- CTA buttons

CARD 3 — "Сыроварня" (NEW):
- Badge: grey "Новое для вас · 82%"
- "Сыроварня" · "Европейская · 15 мин · ~900 ₽"
- Why: "Похоже на ваши удачные выборы"
- CTA buttons

Cards: surface-container-low bg, 16px rounded, ambient shadow, NO borders
Bottom floating nav bar (same as home)
`
  },
  {
    name: "04-venue-detail",
    prompt: `${DESIGN_CONTEXT}

Design the VENUE DETAIL screen for "Joly Woo" restaurant.

HERO: Full-width food photo (280px), overlapping rounded card below

TOP SECTION (overlapping the photo by 24px):
- Name: "Joly Woo" — display Noto Serif large
- "Пан-азиатская кухня" subtitle
- Row: "8 мин" icon · "~650 ₽" icon · "Открыто до 22:00" icon
- Address: "ул. Ленина, 42" small muted
- Phone: "+7 (833) 123-45-67" small muted

SECTION "Почему выбрали":
- 5 short bullets with checkmark icons:
  "8 минут пешком от вас"
  "Можно уложиться в 35 минут"
  "4 блюда без молочки в меню"
  "Вы были здесь 6 раз за 2 месяца"
  "Высокий рейтинг у похожих пользователей"

SECTION "2 лучших набора" — two side-by-side cards:
Card A "Лёгкий белковый — 590 ₽":
- Пад Тай с курицей — 390₽
- Мисо-суп — 200₽
- "32г белка · 480 ккал"

Card B "Более сытный — 830 ₽":
- Том Ям с креветками — 450₽
- Рис с овощами — 180₽
- Спринг-роллы — 200₽
- "28г белка · 720 ккал"

SECTION "Ещё подходит" — compact list:
- Вок с тофу — 350₽ (веган)
- Фо Бо — 420₽

SECTION "Что уточнить":
Warning-styled block (error-container bg):
"Соусы могут содержать молочные компоненты — уточните у официанта"

STICKY BOTTOM BAR (glassmorphism):
"Маршрут" terracotta button + "Позвонить" outline button
`
  },
  {
    name: "05-feedback",
    prompt: `${DESIGN_CONTEXT}

Design the POST-MEAL FEEDBACK screen — very simple, quick, 15-second completion.

HEADER: "Как прошло?" in Noto Serif headline

CARD with warm background:
Restaurant name: "Joly Woo" with small photo thumbnail
Date: "Сегодня, 13:40"

QUESTION 1: "Как в целом?"
3 large emoji-style buttons in a row:
😊 "Отлично" · 😐 "Нормально" · 😕 "Не подошло"
"Отлично" is selected (terracotta border glow)

QUESTION 2: "Рекомендация попала в запрос?"
3 pill chips: "Точно попала" (selected) · "Частично" · "Не попала"

QUESTION 3: "Что выбрали?"
4 pill chips: "Набор 1" (selected, show name "Лёгкий белковый") · "Набор 2" · "Другое" · "Не пошёл"

BOTTOM:
Terracotta CTA: "Отправить отзыв"
Small muted link: "Пропустить"

Clean, minimal, lots of whitespace. Cream background.
NO bottom nav on this screen.
`
  }
];

async function main() {
  const outDir = "stitch/webapp";
  mkdirSync(outDir, { recursive: true });

  console.log("Creating Stitch project...");
  const project = await stitch.createProject("Food Concierge WebApp");

  for (const s of screens) {
    console.log(`\n🎨 Generating: ${s.name}...`);
    const screen = await project.generate(s.prompt, "MOBILE", "GEMINI_3_PRO");

    const imageUrl = await screen.getImage();
    const htmlUrl = await screen.getHtml();

    console.log(`  📸 Image: ${imageUrl}`);

    // Download HTML
    const htmlRes = await fetch(htmlUrl);
    const html = await htmlRes.text();
    writeFileSync(`${outDir}/${s.name}.html`, html, "utf-8");
    console.log(`  💾 Saved: ${outDir}/${s.name}.html`);

    // Download image
    const imgRes = await fetch(imageUrl);
    const imgBuf = Buffer.from(await imgRes.arrayBuffer());
    writeFileSync(`${outDir}/${s.name}.png`, imgBuf);
    console.log(`  💾 Saved: ${outDir}/${s.name}.png`);
  }

  console.log("\n✅ All 5 screens generated!");
}

main().catch(console.error);
