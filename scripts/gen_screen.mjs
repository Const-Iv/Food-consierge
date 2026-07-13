import { stitch } from "@google/stitch-sdk";
import { writeFileSync, mkdirSync } from "fs";

import { requireEnv } from "./require_env.mjs";

process.env.STITCH_API_KEY = requireEnv("STITCH_API_KEY");

const DESIGN = `Style: warm cream background #fefccf, terracotta primary #9f402d, amber secondary #795900, amber container #ffbf00, Noto Serif bold headlines, Inter body text, rounded corners 16px cards, NO borders — use tonal surface shifts, Material Symbols Outlined icons, ambient shadows (6% opacity, 32px blur). Russian language. Mobile 375px.`;

const screenIndex = parseInt(process.argv[2] || "1");

const screens = {
  1: {
    name: "01-home",
    prompt: `${DESIGN}

Mobile food concierge HOME screen.

Top bar: location pin icon + "Киров, центр · 13:00" left, "Food Concierge" serif title right in terracotta.

Large serif headline: "Где сегодня поесть?"
Subtitle: "Подберём место и блюда под ваш запрос"

Two rows of rounded pill chips:
Row 1: "Быстро поесть" "До 1000 ₽" "Для встречи" "Без молочки"
Row 2: "Белковый обед" "Рядом 10 мин" "С собой"

Context line small muted: "35 минут · рядом с офисом · без молочки"

Large terracotta gradient button: "Подобрать место"

Bottom floating nav bar with glassmorphism: Подобрать (active terracotta), История, Профиль`
  },
  2: {
    name: "02-clarifier",
    prompt: `${DESIGN}

Mobile quick selection screen. Back arrow + "Уточним запрос" header.

4 question blocks with pill chip selectors:

"Сколько времени?" — pills: 15 мин, 30 мин (selected terracotta), 45+ мин
"Бюджет" — pills: до 700₽, до 1000₽ (selected), до 1500₽, без лимита
"Формат" — pills: На месте (selected), С собой, Доставка
"Сценарий" — pills: Быстро (selected), Встреча, Спокойно, После тренировки

Large terracotta button: "Найти варианты →"
Cream background, no bottom nav.`
  },
  3: {
    name: "03-results",
    prompt: `${DESIGN}

Mobile results screen with 3 restaurant cards.

Header serif: "3 варианта рядом"
Subtitle: "2 надёжных + 1 новое"
Small amber chips: "35 мин" "до 1000₽" "без молочки"

Card 1 "Joly Woo": food photo top, amber badge "Ваше место · 98%", subtitle "Пан-азиатская · 8 мин · ~650₽", italic quote "Рядом, быстро, без молочки", two menu sets with prices, terracotta "Маршрут" button.

Card 2 "Хинкальная №1": amber badge "Часто выбираете · 92%", "Грузинская · 12 мин · ~700₽", two menu sets.

Card 3 "Сыроварня": grey badge "Новое для вас · 82%", "Европейская · 15 мин · ~900₽".

Cards on warm cream surface, ambient shadows. Bottom nav bar.`
  },
  4: {
    name: "04-venue-detail",
    prompt: `${DESIGN}

Mobile venue detail screen for "Joly Woo".

Hero food photo full width, overlapping card below.
Name "Joly Woo" large serif, "Пан-азиатская кухня" subtitle.
Row: "8 мин" · "~650₽" · "До 22:00" with icons.
Address and phone.

Section "Почему выбрали": 5 checkmark bullets.

Section "2 набора": two side-by-side cards with dish names, prices, КБЖУ.
Set A "Лёгкий — 590₽": Пад Тай 390₽, Мисо-суп 200₽
Set B "Сытный — 830₽": Том Ям 450₽, Рис 180₽, Роллы 200₽

Warning block: "Соусы уточните у официанта"
Sticky bottom: "Маршрут" + "Позвонить" buttons.`
  },
  5: {
    name: "05-feedback",
    prompt: `${DESIGN}

Mobile feedback screen, very simple.
Header serif: "Как прошло?"

Restaurant card: "Joly Woo" with small thumbnail, "Сегодня, 13:40"

Q1 "Как в целом?" — 3 large buttons: Отлично (selected glowing), Нормально, Не подошло

Q2 "Рекомендация попала?" — pills: Точно попала (selected), Частично, Не попала

Q3 "Что выбрали?" — pills: Набор 1 (selected), Набор 2, Другое, Не пошёл

Terracotta button "Отправить" + muted "Пропустить" link. No bottom nav.`
  }
};

const s = screens[screenIndex];
if (!s) { console.error("Usage: node gen_screen.mjs [1-5]"); process.exit(1); }

const outDir = "stitch/webapp";
mkdirSync(outDir, { recursive: true });

console.log(`Creating project & generating ${s.name}...`);
const project = await stitch.createProject("Food Concierge WebApp");

// Raw API call to get full response
const raw = await project.client.callTool("generate_screen_from_text", {
  projectId: project.projectId,
  prompt: s.prompt,
  deviceType: "MOBILE",
  modelId: "GEMINI_3_PRO"
});

// Find the design component (may be at index 0 or 1)
let screenData = null;
for (const comp of raw.outputComponents) {
  if (comp.design && comp.design.screens && comp.design.screens.length > 0) {
    screenData = comp.design.screens[0];
    break;
  }
}

if (!screenData) {
  console.error("No screen found in response. Components:", raw.outputComponents.map(c => Object.keys(c)));
  process.exit(1);
}

console.log("Screen title:", screenData.title);

// htmlCode and screenshot are objects with { downloadUrl, mimeType, name }
const htmlUrl = screenData.htmlCode?.downloadUrl;
const screenshotUrl = screenData.screenshot?.downloadUrl;

if (htmlUrl) {
  const htmlRes = await fetch(htmlUrl);
  const html = await htmlRes.text();
  writeFileSync(`${outDir}/${s.name}.html`, html, "utf-8");
  console.log(`💾 HTML saved: ${outDir}/${s.name}.html (${html.length} chars)`);
}

if (screenshotUrl) {
  const imgRes = await fetch(screenshotUrl);
  writeFileSync(`${outDir}/${s.name}.png`, Buffer.from(await imgRes.arrayBuffer()));
  console.log(`💾 Image saved: ${outDir}/${s.name}.png`);
}

console.log(`✅ Done: ${s.name}`);
