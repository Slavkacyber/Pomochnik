import logging
import aiohttp
from aiogram import types, Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton

from db import log_event, has_active_subscription
from translate import get_translation

logger = logging.getLogger(__name__)

ai_router = Router()

# --- Настройки OpenRouter (Gemini 2.0 Flash) ---
API_KEY = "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"
API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL_NAME = "deepseek/deepseek-chat"  # DeepSeek (тоже бесплатно)

YOUR_SITE_URL = "https://t.me/your_bot"
YOUR_APP_NAME = "NeiroHamBot"

class AIStates(StatesGroup):
    chatting = State()

# Клавиатура на время чата с ИИ
def get_chat_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=get_translation("main_menu", user_id))]],
        resize_keyboard=True
    )

SYSTEM_PROMPT = (
    "Ты — нейро-хам. Отвечай дерзко, используй уличный жаргон, но не оскорбляй напрямую. "
    "Обращайся на «ты», будь наглым и самоуверенным, иногда подкалывай. "
    "Оставайся полезным: отвечай на вопросы по делу, но с характером."
)

async def call_openrouter_ai(prompt: str) -> str:
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "HTTP-Referer": YOUR_SITE_URL,
        "X-OpenRouter-Title": YOUR_APP_NAME,
        "Content-Type": "application/json"
    }
    data = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ],
        "max_tokens": 400
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url=API_URL, headers=headers, json=data) as resp:
                result = await resp.json()
                if resp.status == 200 and "choices" in result:
                    return result["choices"][0]["message"]["content"]
                else:
                    logger.error(f"OpenRouter API error: {result}")
                    if "error" in result:
                        return f"❌ Ошибка OpenRouter: {result['error'].get('message', 'Неизвестно')}"
                    return "❌ Неизвестная ошибка при обращении к AI."
    except Exception as e:
        logger.error(f"OpenRouter API exception: {e}")
        return "❌ Сетевая ошибка, попробуйте позже."

# --- Обработчики ---
@ai_router.message(lambda msg: msg.text == get_translation("ai_ham", msg.from_user.id))
async def enter_chat(message: types.Message, state: FSMContext):
    """Вход в режим общения с ИИ – сразу по Reply‑кнопке."""
    user_id = message.from_user.id
    
    if not has_active_subscription(user_id):
        await message.answer(
            "❌ Ваша подписка истекла.\n\n💎 Продлите подписку за 99₽ в главном меню → «💎 Купить подписку».",
            parse_mode="HTML"
        )
        return
    
    log_event("ИИ-Хам", "Нейро-хам", user_id)
    await state.set_state(AIStates.chatting)
    await message.answer(
        get_translation("ai_enter_chat", user_id=user_id),
        reply_markup=get_chat_keyboard(user_id)
    )

@ai_router.message(StateFilter(AIStates.chatting), F.text == get_translation("main_menu", lambda msg: msg.from_user.id))
async def exit_chat(message: types.Message, state: FSMContext):
    """Выход из чата и возврат главной клавиатуры."""
    await state.clear()
    from main import get_main_kb
    await message.answer(
        get_translation("main_menu", user_id=message.from_user.id),
        reply_markup=get_main_kb(message.from_user.id)
    )

@ai_router.message(StateFilter(AIStates.chatting))
async def handle_chat(message: types.Message, state: FSMContext):
    prompt = message.text.strip()
    if not prompt:
        await message.reply(get_translation("ai_empty", user_id=message.from_user.id))
        return

    logger.info(f"👤 Пользователь {message.from_user.id} ({message.from_user.username}): {prompt}")

    sent = await message.reply(get_translation("ai_thinking", user_id=message.from_user.id))
    answer = await call_openrouter_ai(prompt)

    logger.info(f"🤖 Нейро-хам: {answer[:200]}")
    await sent.edit_text(answer)
