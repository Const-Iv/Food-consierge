import asyncio

from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from bot_wiki.config import DB_PATH, CLAUDE_PROXY_URL
from bot_wiki.wiki_engine import search

router = Router()

# Default city coordinates (Kirov)
DEFAULT_LAT = 58.6035
DEFAULT_LON = 49.6680


class UserState(StatesGroup):
    location = State()  # stores {"lat": float, "lon": float}


@router.message(CommandStart())
async def handle_start(message: Message, state: FSMContext) -> None:
    await message.answer(
        "Привет! Я помогу найти заведение в Кирове 🍽\n\n"
        "Напишите что ищете — например:\n"
        "• «хочу пиццу до 800р»\n"
        "• «уютное место для деловой встречи»\n"
        "• «вегетарианское кафе»\n\n"
        "Или отправьте геолокацию для более точного поиска."
    )


@router.message(F.location)
async def handle_location(message: Message, state: FSMContext) -> None:
    await state.update_data(
        lat=message.location.latitude,
        lon=message.location.longitude,
    )
    await message.answer("📍 Геолокация получена! Теперь напишите что ищете.")


@router.message(F.text)
async def handle_text(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    lat = data.get("lat", DEFAULT_LAT)
    lon = data.get("lon", DEFAULT_LON)

    user_id = message.from_user.id if message.from_user else None

    await message.answer("🔍 Ищу для вас...")

    try:
        cards, venues = await asyncio.to_thread(
            search, DB_PATH, CLAUDE_PROXY_URL, message.text, lat, lon, user_id
        )
    except Exception:
        await message.answer("⚠️ Произошла ошибка при поиске. Попробуйте ещё раз.")
        return

    if not cards:
        await message.answer(
            "😔 Ничего не нашёл по вашему запросу.\n\n"
            "Попробуйте:\n"
            "• Изменить запрос\n"
            "• Убрать ограничения по бюджету\n"
            "• Написать другой тип заведения"
        )
        return

    for card in cards:
        await message.answer(card)

    await message.answer("💡 Уточните запрос если хотите другие варианты.")
