import io
import logging
import re
import aiohttp
from datetime import datetime

from aiogram import types, Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton
from aiogram.types import BufferedInputFile

from translate import get_translation

logger = logging.getLogger(__name__)

telegram_router = Router()

class TelegramStates(StatesGroup):
    waiting_username = State()
    waiting_link = State()
    waiting_avatar_username = State()
    waiting_registration_id = State()
    waiting_generate_link_id = State()
    waiting_check_user = State()   # замена last_seen

# ───────────────── Клавиатуры ─────────────────
def telegram_main_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("tg_find_id", user_id)),
             KeyboardButton(text=get_translation("tg_my_id", user_id))],
            [KeyboardButton(text=get_translation("tg_parse_link", user_id)),
             KeyboardButton(text=get_translation("tg_avatar", user_id))],
            [KeyboardButton(text=get_translation("tg_reg_date", user_id)),
             KeyboardButton(text=get_translation("tg_generate_link", user_id))],
            [KeyboardButton(text=get_translation("tg_check_user", user_id))],  # вместо last_seen
            [KeyboardButton(text=get_translation("main_menu", user_id))]
        ],
        resize_keyboard=True
    )

def back_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Назад (Telegram)"), KeyboardButton(text="🏠 Главное меню")]],
        resize_keyboard=True
    )

# ───────────────── Вход в модуль ─────────────────
@telegram_router.message(lambda msg: msg.text == get_translation("telegram_utils", msg.from_user.id))
async def enter_telegram(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("tg_menu", user_id=user_id),
                         reply_markup=telegram_main_kb(user_id))

# ───────────────── Навигация ─────────────────
@telegram_router.message(F.text == "🔙 Назад (Telegram)")
async def back_to_telegram_menu(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("tg_menu", user_id=user_id),
                         reply_markup=telegram_main_kb(user_id))

@telegram_router.message(F.text == "🏠 Главное меню")
async def go_main(message: types.Message, state: FSMContext):
    await state.clear()
    from main import get_main_kb
    user_id = message.from_user.id
    await message.answer(get_translation("main_menu", user_id=user_id),
                         reply_markup=get_main_kb(user_id))

# ==================== НАЙТИ ID ПО @USERNAME ====================
@telegram_router.message(lambda msg: msg.text == get_translation("tg_find_id", msg.from_user.id))
async def start_find_id(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await message.answer(get_translation("tg_find_id_prompt", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(TelegramStates.waiting_username)

@telegram_router.message(StateFilter(TelegramStates.waiting_username))
async def find_id_by_username(message: types.Message, state: FSMContext):
    if message.text in ["🔙 Назад (Telegram)", "🏠 Главное меню"]:
        return
    user_id = message.from_user.id
    username = message.text.strip().lstrip('@')
    if not username:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return

    try:
        chat = await message.bot.get_chat(f"@{username}")
        text = (
            f"🔍 <b>{get_translation('tg_user_info', user_id)} @{username}</b>\n"
            f"🆔 ID: <code>{chat.id}</code>\n"
            f"👤 {chat.first_name or ''} {chat.last_name or ''}\n"
        )
        if chat.photo:
            file = await message.bot.get_file(chat.photo.big_file_id)
            photo_bytes = await message.bot.download_file(file.file_path)
            await message.answer_photo(
                BufferedInputFile(photo_bytes.getvalue(), filename="avatar.jpg"),
                caption=text
            )
        else:
            await message.answer(text)
    except Exception:
        # fallback через raw API (если основной не сработал)
        try:
            async with aiohttp.ClientSession() as session:
                token = message.bot.token
                url = f"https://api.telegram.org/bot{token}/getChat?chat_id=@{username}"
                async with session.get(url) as resp:
                    data = await resp.json()
                    if data.get("ok") and data.get("result"):
                        chat_info = data["result"]
                        text = (
                            f"🔍 <b>{get_translation('tg_user_info', user_id)} @{username}</b>\n"
                            f"🆔 ID: <code>{chat_info['id']}</code>\n"
                            f"👤 {chat_info.get('first_name', '')} {chat_info.get('last_name', '')}\n"
                        )
                        await message.answer(text)
                    else:
                        await message.answer(get_translation("tg_user_not_found", user_id=user_id))
        except Exception as ex:
            logger.error(f"Error finding user: {ex}")
            await message.answer(get_translation("tg_user_not_found", user_id=user_id))
    await state.clear()

# ==================== УЗНАТЬ СВОЙ ID ====================
@telegram_router.message(lambda msg: msg.text == get_translation("tg_my_id", msg.from_user.id))
async def show_my_id(message: types.Message):
    user_id = message.from_user.id
    await message.answer(
        f"🆔 {get_translation('tg_my_id_result', user_id=user_id)}: <code>{user_id}</code>"
    )

# ==================== РАЗОБРАТЬ ССЫЛКУ ====================
@telegram_router.message(lambda msg: msg.text == get_translation("tg_parse_link", msg.from_user.id))
async def start_parse_link(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await message.answer(get_translation("tg_parse_link_prompt", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(TelegramStates.waiting_link)

@telegram_router.message(StateFilter(TelegramStates.waiting_link))
async def parse_link(message: types.Message, state: FSMContext):
    if message.text in ["🔙 Назад (Telegram)", "🏠 Главное меню"]:
        return
    user_id = message.from_user.id
    link = message.text.strip()
    match = re.search(r'(?:https?://)?t(?:elegram)?\.me/c/(\d+)/(\d+)', link)
    if match:
        chat_id = int("-100" + match.group(1))
        msg_id = int(match.group(2))
        text = (
            f"🔗 <b>{get_translation('tg_link_parsed', user_id)}:</b>\n"
            f"📨 Chat ID: <code>{chat_id}</code>\n"
            f"💬 Message ID: <code>{msg_id}</code>"
        )
    else:
        match = re.search(r'(?:https?://)?t(?:elegram)?\.me/([a-zA-Z0-9_]+)', link)
        if match:
            username = match.group(1)
            text = f"🔗 @{username}\n{get_translation('tg_use_find_id', user_id)}"
        else:
            text = get_translation("tg_invalid_link", user_id=user_id)
    await message.answer(text)
    await state.clear()

# ==================== АВАТАР ПОЛЬЗОВАТЕЛЯ ====================
@telegram_router.message(lambda msg: msg.text == get_translation("tg_avatar", msg.from_user.id))
async def start_avatar(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await message.answer(get_translation("tg_avatar_prompt", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(TelegramStates.waiting_avatar_username)

@telegram_router.message(StateFilter(TelegramStates.waiting_avatar_username))
async def get_avatar(message: types.Message, state: FSMContext):
    if message.text in ["🔙 Назад (Telegram)", "🏠 Главное меню"]:
        return
    user_id = message.from_user.id
    username = message.text.strip().lstrip('@')
    try:
        chat = await message.bot.get_chat(f"@{username}")
        if chat.photo:
            file = await message.bot.get_file(chat.photo.big_file_id)
            photo_bytes = await message.bot.download_file(file.file_path)
            await message.answer_photo(
                BufferedInputFile(photo_bytes.getvalue(), filename="avatar.jpg"),
                caption=f"📸 @{username}"
            )
        else:
            await message.answer(get_translation("tg_no_avatar", user_id=user_id))
    except Exception:
        await message.answer(get_translation("tg_user_not_found", user_id=user_id))
    await state.clear()

# ==================== ДАТА РЕГИСТРАЦИИ ====================
@telegram_router.message(lambda msg: msg.text == get_translation("tg_reg_date", msg.from_user.id))
async def start_reg_date(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await message.answer(get_translation("tg_reg_date_prompt", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(TelegramStates.waiting_registration_id)

@telegram_router.message(StateFilter(TelegramStates.waiting_registration_id))
async def get_registration_date(message: types.Message, state: FSMContext):
    if message.text in ["🔙 Назад (Telegram)", "🏠 Главное меню"]:
        return
    user_id = message.from_user.id
    target = message.text.strip()
    try:
        uid = int(target)
    except ValueError:
        # попытка получить ID через username
        username = target.lstrip('@')
        try:
            chat = await message.bot.get_chat(f"@{username}")
            uid = chat.id
        except:
            await message.answer(get_translation("tg_user_not_found", user_id=user_id))
            await state.clear()
            return

    # расчет даты регистрации по алгоритму Telegram
    if uid > 0:
        timestamp = (uid >> 22) + 1296163200
    else:
        timestamp = ((uid + 1000000000000) >> 22) + 1296163200

    date = datetime.fromtimestamp(timestamp).strftime("%d.%m.%Y %H:%M")
    await message.answer(
        f"⏰ {get_translation('tg_approx_reg', user_id=user_id)}: <b>{date}</b>"
    )
    await state.clear()

# ==================== ГЕНЕРАТОР ССЫЛОК ====================
@telegram_router.message(lambda msg: msg.text == get_translation("tg_generate_link", msg.from_user.id))
async def start_generate_link(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await message.answer(get_translation("tg_generate_link_prompt", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(TelegramStates.waiting_generate_link_id)

@telegram_router.message(StateFilter(TelegramStates.waiting_generate_link_id))
async def generate_link(message: types.Message, state: FSMContext):
    if message.text in ["🔙 Назад (Telegram)", "🏠 Главное меню"]:
        return
    user_id = message.from_user.id
    try:
        tg_id = int(message.text.strip())
    except ValueError:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    if tg_id > 0:
        link = f"tg://user?id={tg_id}"
    else:
        try:
            chat = await message.bot.get_chat(tg_id)
            if chat.username:
                link = f"https://t.me/{chat.username}"
            else:
                invite_link = await chat.export_invite_link()
                link = invite_link
        except:
            link = f"tg://chat?id={tg_id}"
    await message.answer(
        f"🔗 {get_translation('tg_generated_link', user_id=user_id)}:\n<code>{link}</code>"
    )
    await state.clear()

# ==================== ПРОВЕРКА ПОЛЬЗОВАТЕЛЯ (бывший last seen) ====================
@telegram_router.message(lambda msg: msg.text == get_translation("tg_check_user", msg.from_user.id))
async def start_check_user(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await message.answer(get_translation("tg_check_user_prompt", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(TelegramStates.waiting_check_user)

@telegram_router.message(StateFilter(TelegramStates.waiting_check_user))
async def check_user(message: types.Message, state: FSMContext):
    if message.text in ["🔙 Назад (Telegram)", "🏠 Главное меню"]:
        return
    user_id = message.from_user.id
    target = message.text.strip()
    try:
        # пробуем как числовой ID
        uid = int(target)
        try:
            chat = await message.bot.get_chat(uid)
            await message.answer(
                f"✅ Пользователь найден.\n"
                f"🆔 ID: <code>{uid}</code>\n"
                f"👤 {'@' + chat.username if chat.username else 'нет username'}"
            )
        except:
            await message.answer(get_translation("tg_user_not_found", user_id=user_id))
    except ValueError:
        # считаем, что это username
        username = target.lstrip('@')
        try:
            chat = await message.bot.get_chat(f"@{username}")
            await message.answer(
                f"✅ Пользователь найден.\n"
                f"🆔 ID: <code>{chat.id}</code>\n"
                f"👤 @{username}"
            )
        except:
            await message.answer(get_translation("tg_user_not_found", user_id=user_id))
    await state.clear()