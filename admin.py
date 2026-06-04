import time
import psutil
from datetime import datetime, timedelta
from aiogram import types, Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import StateFilter
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton
from db import (
    get_stats, get_users, get_setting, update_setting,
    add_scheduled_message, log_error, get_error_logs,
    clean_old_stats, get_user_count, get_requests_last_minute
)
from translate import get_translation

admin_router = Router()
ADMIN_ID = 7806109749  

start_time = time.time()

class BroadcastStates(StatesGroup):
    waiting_text = State()
    waiting_schedule_time = State()

class AdminSettingsStates(StatesGroup):
    greeting = State()
    ad = State()
    promo_code = State()
    promo_days = State()
    promo_max_uses = State()
    promo_valid_until = State()
    deleting_promo = State()

def get_admin_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("admin_stats", user_id)),
             KeyboardButton(text=get_translation("admin_users", user_id))],
            [KeyboardButton(text=get_translation("admin_broadcast", user_id)),
             KeyboardButton(text=get_translation("admin_schedule", user_id))],
            [KeyboardButton(text=get_translation("admin_info", user_id)),
             KeyboardButton(text=get_translation("admin_errors", user_id))],
            [KeyboardButton(text=get_translation("admin_clean", user_id)),
             KeyboardButton(text=get_translation("admin_greeting", user_id))],
            [KeyboardButton(text=get_translation("admin_ad", user_id)),
             KeyboardButton(text=get_translation("main_menu", user_id))],
        ],
        resize_keyboard=True
    )

def format_msk(iso_timestamp: str) -> str:
    dt = datetime.fromisoformat(iso_timestamp)
    msk = dt + timedelta(hours=3)
    return msk.strftime("%d.%m.%Y %H:%M")

def user_display(uid, username: str = None) -> str:
    if username:
        return f"@{username}"
    return f'<a href="tg://user?id={uid}">Пользователь {uid}</a>'

def check_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID

# === Обработчики Reply-кнопок (все с проверкой текста внутри или лямбдами) ===

@admin_router.message(lambda msg: msg.text == get_translation("admin", msg.from_user.id))
async def admin_menu(message: types.Message, state: FSMContext):
    if not check_admin(message.from_user.id): return
    user_id = message.from_user.id
    await message.answer(get_translation("admin_panel", user_id=user_id),
                         reply_markup=get_admin_keyboard(user_id))

@admin_router.message(lambda msg: msg.text == get_translation("admin_stats", msg.from_user.id))
async def show_stats(msg: types.Message):
    if not check_admin(msg.from_user.id): return
    stats, total = get_stats()
    user_count = get_user_count()
    avg = total / user_count if user_count else 0
    text = f"📊 <b>{get_translation('admin_stats', msg.from_user.id)}</b>\n👥 {get_translation('admin_users', msg.from_user.id)}: {user_count}\n📈 {get_translation('total_events', msg.from_user.id)}: {total}\n🔹 {get_translation('avg_actions', msg.from_user.id)}: {avg:.1f}\n\n"
    for module, submods in stats.items():
        text += f"🔸 <b>{module}</b>\n"
        for submodule, count in submods.items():
            text += f"   └ {submodule}: {count}\n"
    await msg.answer(text)

@admin_router.message(lambda msg: msg.text == get_translation("admin_users", msg.from_user.id))
async def show_users(msg: types.Message):
    if not check_admin(msg.from_user.id): return
    users = get_users()
    if not users:
        await msg.answer(f"👥 {get_translation('no_users', msg.from_user.id)}")
        return
    text = f"👥 <b>{get_translation('all_users', msg.from_user.id)} ({len(users)})</b>\n\n"
    for uid, first_seen, username in users:
        link = user_display(uid, username)
        time_str = format_msk(first_seen)
        text += f"• {link}\n   🕒 {time_str} (МСК)\n"
    if len(text) > 4000:
        text = text[:4000]
    await msg.answer(text, disable_web_page_preview=True)

@admin_router.message(lambda msg: msg.text == get_translation("admin_broadcast", msg.from_user.id))
async def broadcast_start(msg: types.Message, state: FSMContext):
    if not check_admin(msg.from_user.id): return
    await msg.answer(f"📨 {get_translation('enter_broadcast_text', msg.from_user.id)}:")
    await state.set_state(BroadcastStates.waiting_text)

@admin_router.message(StateFilter(BroadcastStates.waiting_text))
async def broadcast_send(msg: types.Message, state: FSMContext):
    if not check_admin(msg.from_user.id):
        await state.clear()
        return
    # Проверяем, не является ли сообщение командой (на случай, если пользователь передумал)
    if msg.text in ["📊 Статистика", "👥 Пользователи", "📨 Рассылка", "⏰ Отлож. рассылка", "ℹ️ О боте", "📋 Лог ошибок", "🧹 Очистка", "✏️ Приветствие", "📢 Реклама", "🏠 Главное меню"]:
        return
    text = msg.text
    users = get_users()
    sent = 0
    for uid, *_ in users:
        try:
            await msg.bot.send_message(chat_id=uid, text=text)
            sent += 1
        except Exception as e:
            log_error("broadcast", f"User {uid}: {e}")
    await msg.answer(f"✅ {get_translation('broadcast_done', msg.from_user.id)} {sent}/{len(users)}.")
    await state.clear()

@admin_router.message(lambda msg: msg.text == get_translation("admin_schedule", msg.from_user.id))
async def schedule_start(msg: types.Message, state: FSMContext):
    if not check_admin(msg.from_user.id): return
    await msg.answer(
        f"⏰ {get_translation('enter_schedule_format', msg.from_user.id)}:\n<code>ТЕКСТ|ДД.ММ.ГГГГ ЧЧ:ММ</code>\n\n"
        f"{get_translation('schedule_example', msg.from_user.id)}: <code>Всем привет!|25.12.2025 18:00</code>"
    )
    await state.set_state(BroadcastStates.waiting_schedule_time)

@admin_router.message(StateFilter(BroadcastStates.waiting_schedule_time))
async def schedule_add(msg: types.Message, state: FSMContext):
    if not check_admin(msg.from_user.id):
        await state.clear()
        return
    # Игнорируем команды меню
    if msg.text in ["📊 Статистика", "👥 Пользователи", "📨 Рассылка", "⏰ Отлож. рассылка", "ℹ️ О боте", "📋 Лог ошибок", "🧹 Очистка", "✏️ Приветствие", "📢 Реклама", "🏠 Главное меню"]:
        return
    try:
        text, time_str = msg.text.rsplit("|", 1)
        dt = datetime.strptime(time_str.strip(), "%d.%m.%Y %H:%M")
        msk_dt = dt - timedelta(hours=3)
        add_scheduled_message(text.strip(), msk_dt.isoformat())
        await msg.answer(f"✅ {get_translation('message_scheduled', msg.from_user.id)} {dt.strftime('%d.%m.%Y %H:%M')} (МСК).")
    except Exception:
        await msg.answer(f"❌ {get_translation('invalid_format', msg.from_user.id)}")
    await state.clear()

@admin_router.message(lambda msg: msg.text == get_translation("admin_info", msg.from_user.id))
async def bot_info(msg: types.Message):
    if not check_admin(msg.from_user.id): return
    uptime = timedelta(seconds=int(time.time() - start_time))
    cpu = psutil.cpu_percent(interval=1)
    mem = psutil.virtual_memory().percent
    disk = psutil.disk_usage('/').percent
    users = get_user_count()
    rpm = get_requests_last_minute()
    text = (
        f"ℹ️ <b>{get_translation('admin_info', msg.from_user.id)}</b>\n"
        f"⏱ Uptime: {uptime}\n"
        f"📈 {get_translation('requests_per_minute', msg.from_user.id)}: {rpm}\n"
        f"👥 {get_translation('admin_users', msg.from_user.id)}: {users}\n"
        f"🖥 CPU: {cpu}%\n"
        f"🧠 RAM: {mem}%\n"
        f"💾 Disk: {disk}%"
    )
    await msg.answer(text)

@admin_router.message(lambda msg: msg.text == get_translation("admin_errors", msg.from_user.id))
async def show_errors(msg: types.Message):
    if not check_admin(msg.from_user.id): return
    logs = get_error_logs(10)
    if not logs:
        await msg.answer(f"📋 {get_translation('no_errors', msg.from_user.id)}")
        return
    text = f"📋 <b>{get_translation('last_errors', msg.from_user.id)}:</b>\n\n"
    for ts, module, error in logs:
        text += f"🕒 {format_msk(ts)} | {module}\n{error[:200]}\n\n"
    await msg.answer(text[:4000])

@admin_router.message(lambda msg: msg.text == get_translation("admin_clean", msg.from_user.id))
async def clean_stats(msg: types.Message):
    if not check_admin(msg.from_user.id): return
    clean_old_stats(30)
    await msg.answer(f"🧹 {get_translation('old_stats_cleaned', msg.from_user.id)}")

@admin_router.message(lambda msg: msg.text == get_translation("admin_greeting", msg.from_user.id))
async def edit_greeting_start(msg: types.Message, state: FSMContext):
    if not check_admin(msg.from_user.id): return
    current = get_setting("greeting")
    await msg.answer(f"✏️ {get_translation('current_greeting', msg.from_user.id)}:\n<code>{current}</code>\n\n{get_translation('enter_new_text_or_cancel', msg.from_user.id)}:")
    await state.set_state(AdminSettingsStates.greeting)

@admin_router.message(StateFilter(AdminSettingsStates.greeting))
async def edit_greeting_save(msg: types.Message, state: FSMContext):
    if not check_admin(msg.from_user.id):
        await state.clear()
        return
    # Игнорируем нажатия кнопок меню
    if msg.text in ["📊 Статистика", "👥 Пользователи", "📨 Рассылка", "⏰ Отлож. рассылка", "ℹ️ О боте", "📋 Лог ошибок", "🧹 Очистка", "✏️ Приветствие", "📢 Реклама", "🏠 Главное меню"]:
        return
    update_setting("greeting", msg.text.strip())
    await msg.answer(f"✅ {get_translation('greeting_updated', msg.from_user.id)}")
    await state.clear()

@admin_router.message(lambda msg: msg.text == get_translation("admin_ad", msg.from_user.id))
async def edit_ad_start(msg: types.Message, state: FSMContext):
    if not check_admin(msg.from_user.id): return
    current = get_setting("ad_text")
    await msg.answer(f"📢 {get_translation('current_ad', msg.from_user.id)}:\n<code>{current}</code>\n\n{get_translation('enter_new_text_or_cancel', msg.from_user.id)}:")
    await state.set_state(AdminSettingsStates.ad)

@admin_router.message(StateFilter(AdminSettingsStates.ad))
async def edit_ad_save(msg: types.Message, state: FSMContext):
    if not check_admin(msg.from_user.id):
        await state.clear()
        return
    if msg.text in ["📊 Статистика", "👥 Пользователи", "📨 Рассылка", "⏰ Отлож. рассылка", "ℹ️ О боте", "📋 Лог ошибок", "🧹 Очистка", "✏️ Приветствие", "📢 Реклама", "🏠 Главное меню"]:
        return
    update_setting("ad_text", msg.text.strip())
    await msg.answer(f"✅ {get_translation('ad_updated', msg.from_user.id)}")
    await state.clear()

@admin_router.message(lambda msg: msg.text == get_translation("admin_promos", msg.from_user.id))
async def promo_menu(message: types.Message, state: FSMContext):
    if not check_admin(message.from_user.id): return
    user_id = message.from_user.id
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("admin_list_promos", user_id)),
             KeyboardButton(text=get_translation("admin_create_promo", user_id))],
            [KeyboardButton(text=get_translation("admin_delete_promo", user_id)),
             KeyboardButton(text=get_translation("admin_back", user_id))],
        ],
        resize_keyboard=True
    )
    await message.answer(f"🎁 {get_translation('promo_management', user_id)}:", reply_markup=kb)

@admin_router.message(lambda msg: msg.text == get_translation("admin_list_promos", msg.from_user.id))
async def list_promos(message: types.Message):
    if not check_admin(message.from_user.id): return
    promos = list_promo_codes()
    if not promos:
        await message.answer(f"📋 {get_translation('no_promos', message.from_user.id)}")
        return
    text = f"🎁 <b>{get_translation('active_promos', message.from_user.id)}:</b>\n\n"
    for code, ptype, value, max_uses, used, valid_until in promos:
        if ptype == 'days':
            text += f"<code>{code}</code> — {value} {get_translation('days', message.from_user.id)}, {get_translation('used', message.from_user.id)} {used}/{max_uses}, {get_translation('until', message.from_user.id)} {valid_until or '∞'}\n"
    await message.answer(text)

@admin_router.message(lambda msg: msg.text == get_translation("admin_create_promo", msg.from_user.id))
async def create_promo_start(message: types.Message, state: FSMContext):
    if not check_admin(message.from_user.id): return
    await message.answer(f"➕ {get_translation('enter_promo_code', message.from_user.id)}:")
    await state.set_state(AdminSettingsStates.promo_code)

@admin_router.message(StateFilter(AdminSettingsStates.promo_code))
async def promo_code_entered(message: types.Message, state: FSMContext):
    code = message.text.strip().upper()
    if get_promo_code(code):
        await message.answer(f"❌ {get_translation('code_exists', message.from_user.id)}")
        return
    await state.update_data(promo_code=code)
    await message.answer(f"{get_translation('enter_days', message.from_user.id)} (например, 7):")
    await state.set_state(AdminSettingsStates.promo_days)

@admin_router.message(StateFilter(AdminSettingsStates.promo_days))
async def promo_days_entered(message: types.Message, state: FSMContext):
    try:
        days = int(message.text)
        if days < 1: raise ValueError
    except ValueError:
        await message.answer(f"❌ {get_translation('enter_integer', message.from_user.id)}")
        return
    await state.update_data(promo_days=days)
    await message.answer(f"{get_translation('enter_max_uses', message.from_user.id)}:")
    await state.set_state(AdminSettingsStates.promo_max_uses)

@admin_router.message(StateFilter(AdminSettingsStates.promo_max_uses))
async def promo_max_uses_entered(message: types.Message, state: FSMContext):
    try:
        max_uses = int(message.text)
        if max_uses < 1: raise ValueError
    except ValueError:
        await message.answer(f"❌ {get_translation('enter_integer', message.from_user.id)}")
        return
    await state.update_data(promo_max_uses=max_uses)
    await message.answer(f"{get_translation('enter_valid_until', message.from_user.id)} (ГГГГ-ММ-ДД) или '-' {get_translation('unlimited', message.from_user.id)}:")
    await state.set_state(AdminSettingsStates.promo_valid_until)

@admin_router.message(StateFilter(AdminSettingsStates.promo_valid_until))
async def promo_valid_until_entered(message: types.Message, state: FSMContext):
    valid_until = message.text.strip()
    if valid_until == "-":
        valid_until = None
    else:
        try:
            datetime.strptime(valid_until, "%Y-%m-%d")
        except ValueError:
            await message.answer(f"❌ {get_translation('invalid_date_format', message.from_user.id)}")
            return
    data = await state.get_data()
    add_promo_code(
        code=data["promo_code"],
        promo_type="days",
        value=data["promo_days"],
        max_uses=data["promo_max_uses"],
        valid_until=valid_until,
        created_by=message.from_user.id
    )
    await message.answer(f"✅ {get_translation('promo_created', message.from_user.id)} {data['promo_code']}!")
    await state.clear()

@admin_router.message(lambda msg: msg.text == get_translation("admin_delete_promo", msg.from_user.id))
async def delete_promo_start(message: types.Message, state: FSMContext):
    if not check_admin(message.from_user.id): return
    await message.answer(f"🗑 {get_translation('enter_code_to_delete', message.from_user.id)}:")
    await state.set_state(AdminSettingsStates.deleting_promo)

@admin_router.message(StateFilter(AdminSettingsStates.deleting_promo))
async def delete_promo_finish(message: types.Message, state: FSMContext):
    code = message.text.strip().upper()
    delete_promo_code(code)
    await message.answer(f"🗑 {get_translation('promo_deleted', message.from_user.id)} {code}.")
    await state.clear()

@admin_router.message(lambda msg: msg.text == get_translation("admin_back", msg.from_user.id))
async def back_to_admin_panel(message: types.Message, state: FSMContext):
    if not check_admin(message.from_user.id): return
    user_id = message.from_user.id
    await message.answer(get_translation("admin_panel", user_id=user_id),
                         reply_markup=get_admin_keyboard(user_id))

@admin_router.message(lambda msg: msg.text == get_translation("main_menu", msg.from_user.id))
async def go_main(message: types.Message, state: FSMContext):
    await state.clear()
    from main import get_main_kb
    await message.answer(get_translation("main_menu", user_id=message.from_user.id),
                         reply_markup=get_main_kb(message.from_user.id))