import logging
from datetime import datetime, timedelta
from aiogram import types, Router, F
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from translate import get_translation
from db import (
    get_referral_count,
    get_referral_list,
    can_claim_daily_bonus,
    claim_daily_bonus,
    add_subscription_days,
)

logger = logging.getLogger(__name__)

referral_router = Router()
BOT_USERNAME = "Vsemogysh_bot"
CHANNEL_USERNAME = "@boti_telegtam"
CHANNEL_URL = "https://t.me/boti_telegtam"

def referral_keyboard(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("ref_my_referrals", user_id))],
            [KeyboardButton(text=get_translation("ref_tasks", user_id))],
            [KeyboardButton(text=get_translation("ref_daily_bonus", user_id))],
            [KeyboardButton(text="🔙 Назад (Заработок)"),
             KeyboardButton(text=get_translation("main_menu", user_id))]
        ],
        resize_keyboard=True
    )

async def check_subscription(bot, user_id: int) -> bool:
    """Проверяет, подписан ли пользователь на канал"""
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_USERNAME, user_id=user_id)
        return member.status in ["member", "administrator", "creator"]
    except:
        return False

# ---------- Главное меню заработка ----------
@referral_router.message(lambda msg: msg.text == get_translation("referral", msg.from_user.id))
async def show_referral_menu(message: types.Message):
    user_id = message.from_user.id
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref{user_id}"
    count = get_referral_count(user_id)
    text = get_translation("ref_info", user_id=user_id).format(link=ref_link, count=count)
    await message.answer(text, disable_web_page_preview=True, reply_markup=referral_keyboard(user_id))

# ---------- Список рефералов ----------
@referral_router.message(lambda msg: msg.text == get_translation("ref_my_referrals", msg.from_user.id))
async def show_my_referrals(message: types.Message):
    user_id = message.from_user.id
    refs = get_referral_list(user_id)
    if not refs:
        await message.answer(get_translation("ref_no_referrals", user_id=user_id))
        return
    text = f"📋 <b>{get_translation('ref_list_title', user_id=user_id)} ({len(refs)}):</b>\n\n"
    for i, (uid, username, ts) in enumerate(refs[:20], 1):
        name = f"@{username}" if username else f"<code>{uid}</code>"
        date = ts.split("T")[0] if ts else "?"
        text += f"{i}. {name} — {date}\n"
    if len(refs) > 20:
        text += f"\n... и ещё {len(refs)-20}"
    await message.answer(text)

# ---------- Задания ----------
@referral_router.message(lambda msg: msg.text == get_translation("ref_tasks", msg.from_user.id))
async def show_tasks(message: types.Message):
    user_id = message.from_user.id
    subbed = await check_subscription(message.bot, user_id)

    if subbed:
        new_exp = add_subscription_days(user_id, 1)
        exp_date = datetime.fromisoformat(new_exp).strftime("%d.%m.%Y %H:%M")
        await message.answer(
            get_translation("ref_task_already_subscribed", user_id=user_id).format(expires=exp_date),
            reply_markup=referral_keyboard(user_id)
        )
    else:
        await message.answer(
            get_translation("ref_task_subscribe", user_id=user_id),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(
                        text=get_translation("subscribe_button", user_id=user_id),
                        url=CHANNEL_URL
                    )],
                    [InlineKeyboardButton(
                        text=get_translation("ref_check_task", user_id=user_id),
                        callback_data="check_subscription_task"
                    )]
                ]
            )
        )

@referral_router.callback_query(F.data == "check_subscription_task")
async def process_subscription_task(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    subbed = await check_subscription(callback.bot, user_id)

    if subbed:
        new_exp = add_subscription_days(user_id, 1)
        exp_date = datetime.fromisoformat(new_exp).strftime("%d.%m.%Y %H:%M")
        await callback.message.edit_text(
            get_translation("ref_task_reward_claimed", user_id=user_id).format(days=1, expires=exp_date)
        )
    else:
        await callback.answer(
            get_translation("ref_task_not_subscribed", user_id=user_id),
            show_alert=True
        )

# ---------- Ежедневный бонус ----------
@referral_router.message(lambda msg: msg.text == get_translation("ref_daily_bonus", msg.from_user.id))
async def daily_bonus(message: types.Message):
    user_id = message.from_user.id
    if can_claim_daily_bonus(user_id):
        claim_daily_bonus(user_id)
        new_exp = add_subscription_days(user_id, 1)
        exp_date = datetime.fromisoformat(new_exp).strftime("%d.%m.%Y %H:%M")
        await message.answer(
            get_translation("ref_daily_bonus_claimed", user_id=user_id).format(expires=exp_date),
            reply_markup=referral_keyboard(user_id)
        )
    else:
        import sqlite3 as _sql
        conn = _sql.connect("bot_stats.db")
        cur = conn.cursor()
        cur.execute("SELECT last_claimed FROM daily_bonus WHERE user_id = ?", (user_id,))
        row = cur.fetchone()
        conn.close()
        if row:
            last = datetime.fromisoformat(row[0])
            next_time = last + timedelta(days=30)
            remaining = next_time - datetime.now()
            days = remaining.days
            await message.answer(
                get_translation("ref_daily_bonus_wait", user_id=user_id).format(days=days),
                reply_markup=referral_keyboard(user_id)
            )
        else:
            await message.answer("Ошибка. Попробуйте позже.")

# ---------- Выход из модуля ----------
@referral_router.message(F.text == "🔙 Назад (Заработок)")
async def back_from_referral(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await state.clear()
    from main import get_main_kb
    await message.answer(
        get_translation("main_menu", user_id=user_id),
        reply_markup=get_main_kb(user_id)
    )

@referral_router.message(lambda msg: msg.text == get_translation("main_menu", msg.from_user.id))
async def main_menu_from_referral(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await state.clear()
    from main import get_main_kb
    await message.answer(
        get_translation("main_menu", user_id=user_id),
        reply_markup=get_main_kb(user_id)
    )