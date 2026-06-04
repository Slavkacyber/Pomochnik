import logging
from datetime import datetime, timedelta
from aiogram import types, Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton
from db import get_promo_code, use_promo_code, get_subscription, set_subscription
from translate import get_translation

logger = logging.getLogger(__name__)

promo_router = Router()

class PromoStates(StatesGroup):
    entering_code = State()

BUILTIN_PROMOS = {
    "TEST": 7,
    "WELCOME": 14,
    "PREMIUM": 30,
    "ULTRA": 90,
}

def back_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=get_translation("main_menu", user_id))]],
        resize_keyboard=True
    )

@promo_router.message(lambda msg: msg.text == get_translation("promo_code", msg.from_user.id))
async def enter_promo_mode(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await state.set_state(PromoStates.entering_code)
    await message.answer(
        "🎁 Введи промокод.\n"
        "Можешь вводить сколько угодно.\n"
        "Для выхода нажми кнопку «Назад» или «Главное меню».",
        reply_markup=back_kb(user_id)
    )

@promo_router.message(StateFilter(PromoStates.entering_code))
async def handle_promo_input(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text = message.text.strip()
    back_text = get_translation("back", user_id)
    menu_text = get_translation("main_menu", user_id)

    if text == back_text or text == menu_text:
        await state.clear()
        from main import get_main_kb
        await message.answer(menu_text, reply_markup=get_main_kb(user_id))
        return

    code = text.upper()
    days = None

    # 1. Встроенные промокоды
    if code in BUILTIN_PROMOS:
        days = BUILTIN_PROMOS[code]
    else:
        # 2. Проверка в БД
        promo_db = get_promo_code(code)
        if promo_db:
            if promo_db.get("valid_until"):
                try:
                    valid_until = datetime.strptime(promo_db["valid_until"], "%Y-%m-%d")
                    if datetime.now() > valid_until:
                        await message.answer(
                            f"❌ Промокод <b>{code}</b> истёк.",
                            parse_mode="HTML",
                            reply_markup=back_kb(user_id)
                        )
                        return
                except:
                    pass
            if promo_db.get("used_count", 0) >= promo_db.get("max_uses", 1):
                await message.answer(
                    f"❌ Промокод <b>{code}</b> уже использован.",
                    parse_mode="HTML",
                    reply_markup=back_kb(user_id)
                )
                return
            if use_promo_code(code):
                days = int(promo_db.get("discount_percent", 30))
            else:
                await message.answer(
                    "❌ Ошибка активации.",
                    reply_markup=back_kb(user_id)
                )
                return

    if days is None:
        await message.answer(
            f"❌ Промокод <b>{code}</b> не найден.\n"
            f"💡 Промокоды можно найти https://t.me/boti_telegtam",
            parse_mode="HTML",
            reply_markup=back_kb(user_id)
        )
        return

    days = int(days)
    sub = get_subscription(user_id)
    now = datetime.now()
    if sub:
        try:
            current_exp = datetime.fromisoformat(sub["expires_at"])
            if current_exp > now:
                new_exp = current_exp + timedelta(days=days)
            else:
                new_exp = now + timedelta(days=days)
        except:
            new_exp = now + timedelta(days=days)
    else:
        new_exp = now + timedelta(days=days)

    set_subscription(user_id, new_exp.isoformat())
    expires_str = new_exp.strftime("%d.%m.%Y %H:%M")

    await message.answer(
        f"🎉 Промокод <b>{code}</b> активирован!\n"
        f"➕ Дней: <b>{days}</b>\n"
        f"📅 Подписка до: <b>{expires_str}</b>\n\n"
        f"Вводи следующий промокод или нажми «Назад».",
        parse_mode="HTML",
        reply_markup=back_kb(user_id)
    )