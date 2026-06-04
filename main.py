import asyncio
import aiohttp
import logging
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.context import FSMContext

from currency import currency_router
from converter import converter_router
from calculators import calc_router
from generators import generators_router
from info import info_router
from text_utils import text_router
from ai_assistant import ai_router
from promo import promo_router, PromoStates
from referral import referral_router
from dotenv import load_dotenv
load_dotenv()
from admin import admin_router, get_admin_keyboard
from payments import pay_router
from db import (
    init_db, log_event, add_user, get_setting,
    get_users, log_error, get_pending_scheduled_messages,
    has_active_subscription, get_subscription,
    get_active_weather_alerts, get_weather_alert
)
from translate import get_translation, set_user_language, SUPPORTED_LANGS, DEFAULT_LANG
from telegram_utils import telegram_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

API_TOKEN = "8572676394:AAFtO0AqzfxVsMmyjT9WqGrj6bPBddLjauw"
CHANNEL_USERNAME = "@boti_telegtam"
CHANNEL_URL = "https://t.me/boti_telegtam"
SUBSCRIPTION_PRICE = 99

WEATHER_CODES = {
    0: "☀️ Ясно", 1: "🌤 Преимущественно ясно", 2: "⛅ Переменная облачность",
    3: "☁️ Пасмурно", 45: "🌫 Туман", 48: "🌫 Иней",
    51: "🌧 Морось", 53: "🌧 Морось", 55: "🌧 Морось",
    61: "🌧 Дождь", 63: "🌧 Сильный дождь", 65: "⛈ Ливень",
    71: "❄️ Снег", 73: "❄️ Снег", 75: "❄️ Сильный снег",
    77: "❄️ Снежные зерна", 80: "🌧 Ливни", 81: "🌧 Ливни", 82: "⛈ Сильные ливни",
    85: "❄️ Снегопад", 86: "❄️ Сильный снегопад",
    95: "⛈ Гроза", 96: "⛈ Гроза с градом", 99: "⛈ Гроза с градом"
}

def get_main_kb(user_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("currency", user_id)),
             KeyboardButton(text=get_translation("files", user_id))],
            [KeyboardButton(text=get_translation("calculators", user_id)),
             KeyboardButton(text=get_translation("generators", user_id))],
            [KeyboardButton(text=get_translation("info", user_id)),
             KeyboardButton(text=get_translation("text", user_id))],
            [KeyboardButton(text=get_translation("telegram_utils", user_id)),
             KeyboardButton(text=get_translation("ai_ham", user_id))],
            [KeyboardButton(text=get_translation("admin", user_id)),
             KeyboardButton(text=get_translation("buy_subscription", user_id))],
            [KeyboardButton(text=get_translation("promo_code", user_id)),
             KeyboardButton(text=get_translation("referral", user_id))],
        ],
        resize_keyboard=True
    )

language_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🇷🇺 Русский"), KeyboardButton(text="🇬🇧 English")],
        [KeyboardButton(text="🇩🇪 Deutsch"), KeyboardButton(text="🇪🇸 Español")],
        [KeyboardButton(text="🇫🇷 Français"), KeyboardButton(text="🇮🇹 Italiano")],
        [KeyboardButton(text="🇵🇹 Português"), KeyboardButton(text="🇨🇳 中文")]
    ],
    resize_keyboard=True
)

def get_subscribe_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Подписаться на канал", url=CHANNEL_URL)]
        ]
    )

def get_check_sub_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="✅ Проверить подписку")]],
        resize_keyboard=True
    )

async def check_channel_subscription(bot: Bot, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_USERNAME, user_id=user_id)
        return member.status in ["member", "administrator", "creator"]
    except:
        return False

def get_subscription_message(user_id: int) -> str:
    from db import get_or_create_trial
    trial_info = get_or_create_trial(user_id)
    if trial_info["has_access"]:
        if trial_info["is_trial"]:
            expires_dt = datetime.fromisoformat(trial_info["expires_at"])
            return f"🎉 {get_translation('trial_granted', user_id=user_id)}\n{get_translation('subscription_active_until', user_id=user_id)} {expires_dt.strftime('%d.%m.%Y %H:%M')}"
        else:
            expires_dt = datetime.fromisoformat(trial_info["expires_at"])
            return f"✅ {get_translation('subscription_active_until', user_id=user_id)} {expires_dt.strftime('%d.%m.%Y %H:%M')}"
    else:
        return f"❌ {get_translation('subscription_expired', user_id=user_id)}\n\n💎 {get_translation('renew_subscription', user_id=user_id)} {SUBSCRIPTION_PRICE}₽ → «💎 {get_translation('buy_subscription', user_id=user_id)}»."

async def main():
    init_db()
    bot = Bot(token=API_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()

    dp.include_router(currency_router)
    dp.include_router(converter_router)
    dp.include_router(calc_router)
    dp.include_router(generators_router)
    dp.include_router(info_router)
    dp.include_router(text_router)
    dp.include_router(admin_router)
    dp.include_router(ai_router)
    dp.include_router(pay_router)
    dp.include_router(promo_router)
    dp.include_router(referral_router)
    dp.include_router(telegram_router)

    async def check_scheduled():
        while True:
            msgs = get_pending_scheduled_messages()
            for msg_text in msgs:
                users = get_users()
                for uid, *_ in users:
                    try:
                        await bot.send_message(chat_id=uid, text=msg_text)
                    except Exception as e:
                        log_error("scheduled", f"User {uid}: {e}")
            await asyncio.sleep(60)
    asyncio.create_task(check_scheduled())

    async def check_weather_alerts():
        while True:
            now = datetime.now().strftime("%H:%M")
            alerts = get_active_weather_alerts()
            for user_id, city, lat, lon in alerts:
                alert = get_weather_alert(user_id)
                if alert and alert[1] == now:
                    try:
                        url = (
                            f"https://api.open-meteo.com/v1/forecast"
                            f"?latitude={lat}&longitude={lon}"
                            f"&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code"
                            f"&daily=temperature_2m_max,temperature_2m_min,weather_code"
                            f"&timezone=auto&forecast_days=1"
                        )
                        async with aiohttp.ClientSession() as session:
                            async with session.get(url) as resp:
                                data = await resp.json()
                                current = data["current"]
                                daily = data["daily"]
                                code = WEATHER_CODES.get(current["weather_code"], "❓")
                                text = (
                                    f"🌤 <b>Погода на сегодня — {city}</b>\n\n"
                                    f"{code}\n"
                                    f"🌡 Температура: <b>{current['temperature_2m']}°C</b>\n"
                                    f"💧 Влажность: <b>{current['relative_humidity_2m']}%</b>\n"
                                    f"💨 Ветер: <b>{current['wind_speed_10m']} м/с</b>\n"
                                    f"📅 Макс: {daily['temperature_2m_max'][0]}°C / Мин: {daily['temperature_2m_min'][0]}°C"
                                )
                                await bot.send_message(user_id, text)
                    except Exception as e:
                        logger.error(f"Weather alert error for {user_id}: {e}")
            await asyncio.sleep(60)
    asyncio.create_task(check_weather_alerts())

    @dp.message(Command("start"))
    async def cmd_start(message: types.Message):
        user_id = message.from_user.id
        args = message.text.split()
        if len(args) > 1 and args[1].startswith("ref"):
            try:
                referrer_id = int(args[1][3:])
                if referrer_id != user_id:
                    from db import add_referral
                    add_referral(referrer_id, user_id)
            except ValueError:
                pass

        add_user(user_id, message.from_user.username)
        await message.answer(
            "🌐 Please select your language / Пожалуйста, выберите язык:",
            reply_markup=language_kb
        )

    @dp.message(F.text == "✅ Проверить подписку")
    async def check_subscription(message: types.Message):
        user_id = message.from_user.id
        is_subscribed = await check_channel_subscription(bot, user_id)
        if is_subscribed:
            msg = get_subscription_message(user_id)
            await message.answer(msg, parse_mode="HTML")
            await message.answer(
                get_translation("main_menu", user_id=user_id),
                reply_markup=get_main_kb(user_id)
            )
        else:
            await message.answer(
                get_translation("not_subscribed", user_id=user_id).format(channel_url=CHANNEL_URL),
                parse_mode="HTML",
                reply_markup=get_subscribe_kb()
            )

    @dp.message(F.text.in_([
        "🇷🇺 Русский", "🇬🇧 English", "🇩🇪 Deutsch", "🇪🇸 Español",
        "🇫🇷 Français", "🇮🇹 Italiano", "🇵🇹 Português", "🇨🇳 中文"
    ]))
    async def set_language_handler(message: types.Message):
        lang_map = {
            "🇷🇺 Русский": "ru", "🇬🇧 English": "en", "🇩🇪 Deutsch": "de",
            "🇪🇸 Español": "es", "🇫🇷 Français": "fr", "🇮🇹 Italiano": "it",
            "🇵🇹 Português": "pt", "🇨🇳 中文": "zh"
        }
        lang = lang_map[message.text]
        user_id = message.from_user.id
        set_user_language(user_id, lang)

        await message.answer(get_translation("language_set", lang=lang))

        is_subscribed = await check_channel_subscription(bot, user_id)
        if not is_subscribed:
            await message.answer(
                get_translation("subscribe_required", user_id=user_id).format(channel_url=CHANNEL_URL),
                parse_mode="HTML",
                reply_markup=get_check_sub_kb()
            )
            await message.answer("👇", reply_markup=get_subscribe_kb())
            return

        msg = get_subscription_message(user_id)
        await message.answer(msg, parse_mode="HTML")
        await message.answer(
            get_translation("main_menu", user_id=user_id),
            reply_markup=get_main_kb(user_id)
        )

    @dp.message(lambda msg: msg.text == get_translation("currency", msg.from_user.id))
    async def show_currency_menu(message: types.Message):
        if not has_active_subscription(message.from_user.id):
            await message.answer(get_subscription_message(message.from_user.id), parse_mode="HTML")
            return
        log_event("Главная", "Валюты", message.from_user.id)
        from currency import main_currency_kb
        await message.answer(get_translation("currency_menu", user_id=message.from_user.id), reply_markup=main_currency_kb(message.from_user.id))

    @dp.message(lambda msg: msg.text == get_translation("files", msg.from_user.id))
    async def show_converter_menu(message: types.Message):
        if not has_active_subscription(message.from_user.id):
            await message.answer(get_subscription_message(message.from_user.id), parse_mode="HTML")
            return
        log_event("Главная", "Конвертация файлов", message.from_user.id)
        from converter import converter_main_kb
        await message.answer(get_translation("converter_menu", user_id=message.from_user.id), reply_markup=converter_main_kb(message.from_user.id))

    @dp.message(lambda msg: msg.text == get_translation("calculators", msg.from_user.id))
    async def show_calc_menu(message: types.Message):
        if not has_active_subscription(message.from_user.id):
            await message.answer(get_subscription_message(message.from_user.id), parse_mode="HTML")
            return
        log_event("Главная", "Калькуляторы", message.from_user.id)
        from calculators import calc_main_kb
        await message.answer(get_translation("calc_menu", user_id=message.from_user.id), reply_markup=calc_main_kb(message.from_user.id))

    @dp.message(lambda msg: msg.text == get_translation("generators", msg.from_user.id))
    async def show_generators_menu(message: types.Message):
        if not has_active_subscription(message.from_user.id):
            await message.answer(get_subscription_message(message.from_user.id), parse_mode="HTML")
            return
        log_event("Главная", "Генераторы", message.from_user.id)
        from generators import generators_main_kb
        await message.answer(get_translation("generators_menu", user_id=message.from_user.id), reply_markup=generators_main_kb(message.from_user.id))

    @dp.message(lambda msg: msg.text == get_translation("info", msg.from_user.id))
    async def show_info_menu(message: types.Message):
        if not has_active_subscription(message.from_user.id):
            await message.answer(get_subscription_message(message.from_user.id), parse_mode="HTML")
            return
        log_event("Главная", "Информация", message.from_user.id)
        from info import info_main_kb
        await message.answer(get_translation("info_menu", user_id=message.from_user.id), reply_markup=info_main_kb(message.from_user.id))

    @dp.message(lambda msg: msg.text == get_translation("text", msg.from_user.id))
    async def show_text_utils_menu(message: types.Message):
        if not has_active_subscription(message.from_user.id):
            await message.answer(get_subscription_message(message.from_user.id), parse_mode="HTML")
            return
        log_event("Главная", "Текст", message.from_user.id)
        from text_utils import text_main_kb
        await message.answer(get_translation("text_utils_menu", user_id=message.from_user.id), reply_markup=text_main_kb(message.from_user.id))

    @dp.message(lambda msg: msg.text == get_translation("telegram_utils", msg.from_user.id))
    async def show_telegram_utils_menu(message: types.Message):
        if not has_active_subscription(message.from_user.id):
            await message.answer(get_subscription_message(message.from_user.id), parse_mode="HTML")
            return
        log_event("Главная", "Telegram", message.from_user.id)
        from telegram_utils import telegram_main_kb
        await message.answer(get_translation("tg_menu", user_id=message.from_user.id), reply_markup=telegram_main_kb(message.from_user.id))

    @dp.message(lambda msg: msg.text == get_translation("admin", msg.from_user.id))
    async def enter_admin_mode(message: types.Message):
        await message.answer(get_translation("admin_panel", user_id=message.from_user.id), reply_markup=get_admin_keyboard(message.from_user.id))

    @dp.message(lambda msg: msg.text == get_translation("buy_subscription", msg.from_user.id))
    async def show_subscription_menu(message: types.Message):
        from payments import payment_choice_kb
        await message.answer(get_translation("subscription_menu", user_id=message.from_user.id), reply_markup=payment_choice_kb(message.from_user.id))

    @dp.message(lambda msg: msg.text == get_translation("promo_code", msg.from_user.id))
    async def show_promo_menu(message: types.Message, state: FSMContext):
        user_id = message.from_user.id
        from promo import back_kb
        await state.set_state(PromoStates.entering_code)
        await message.answer("🎁 Введи промокод.", reply_markup=back_kb(user_id))

    @dp.message(lambda msg: msg.text == get_translation("main_menu", msg.from_user.id))
    async def back_to_main(message: types.Message, state: FSMContext):
        await state.clear()
        await message.answer(get_translation("main_menu", user_id=message.from_user.id), reply_markup=get_main_kb(message.from_user.id))

    logger.info("Запуск бота...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())