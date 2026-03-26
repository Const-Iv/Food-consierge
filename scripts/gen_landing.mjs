import { stitch } from "@google/stitch-sdk";

const STITCH_API_KEY = "AQ.Ab8RN6LrDXYbNl1J5ekih1IuYbEe62KqhHNv96hiw6Czhihm7g";
process.env.STITCH_API_KEY = STITCH_API_KEY;

const prompt = `
Design a modern, premium landing page for "Food Concierge" — an AI-powered Telegram bot that gives personalized restaurant recommendations.

**Hero Section:**
- Dark background (#0D0D0D) with warm amber/orange accent (#F5A623)
- Headline: "Еда рядом, которая тебе подойдёт" (subtitle: "AI-консьерж, который знает твои предпочтения")
- Telegram bot CTA button: "Открыть бота в Telegram" (amber color, large)
- Right side: stylized phone mockup showing a Telegram chat with 3 restaurant cards

**How it works (3 steps, horizontal):**
1. 🧬 "Настрой профиль" — укажи предпочтения, ограничения, бюджет (one-time setup)
2. 📍 "Напиши что хочешь" — бот уточнит локацию
3. 🍽️ "Получи 3 рекомендации" — персональные карточки с местом и блюдами

**Features grid (2x2 cards, dark cards with subtle border):**
- 🎯 "Учитывает ограничения" — без лактозы, глютена, вегетарианство
- 💰 "Твой бюджет" — фильтрует по среднему чеку
- 📍 "Рядом с тобой" — рестораны в радиусе 2 км
- 🤖 "Powered by Claude AI" — персонализированные советы, не шаблоны

**Sample recommendation card (visual demo):**
Show one example card:
"🍜 Joly Woo — Пан-азиатская кухня
✓ Без молочки, рядом с тобой (800м)
✓ Пад Тай с курицей — 590₽
✓ Итого ~590₽ / бюджет ок
📍 8 мин пешком"

**Footer:** simple, dark, "Food Concierge © 2026 · Telegram Bot"

**Design style:**
- Dark theme, premium feel
- Amber/orange (#F5A623) as primary accent
- Clean sans-serif typography (Inter-like)
- Subtle card shadows and borders
- Modern SaaS aesthetic but warm and food-focused
- Desktop layout (1440px wide)
`;

async function main() {
  console.log("Creating Stitch project...");
  const project = await stitch.createProject("Food Concierge Landing");

  console.log("Generating landing page...");
  const screen = await project.generate(prompt, "DESKTOP", "GEMINI_3_PRO");

  const imageUrl = await screen.getImage();
  const htmlUrl = await screen.getHtml();

  console.log("\n✅ Done!");
  console.log("📸 Image URL:", imageUrl);
  console.log("🌐 HTML URL:", htmlUrl);

  // Save HTML locally
  const htmlRes = await fetch(htmlUrl);
  const html = await htmlRes.text();

  const fs = await import("fs");
  fs.writeFileSync("landing.html", html, "utf-8");
  console.log("💾 Saved to landing.html");
}

main().catch(console.error);
