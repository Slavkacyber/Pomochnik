import io
import ssl
import socket
import logging
from datetime import datetime, timedelta

import aiohttp
from aiogram import types, Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.types import BufferedInputFile
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton
from PIL import Image
import phonenumbers
from phonenumbers import carrier, geocoder, timezone
import whois

from db import log_event, get_weather_alert, save_weather_alert, delete_weather_alert
from translate import get_translation

logger = logging.getLogger(__name__)

info_router = Router()

class InfoStates(StatesGroup):
    waiting_city = State()
    waiting_ip = State()
    waiting_domain = State()
    waiting_phone = State()
    waiting_compress_quality = State()
    waiting_bin = State()
    waiting_asn = State()
    waiting_mac = State()
    waiting_crypto_address = State()
    waiting_ssl_domain = State()
    waiting_email = State()
    waiting_auto_city = State()
    waiting_auto_time = State()

# ───────────────── Клавиатуры ─────────────────
def info_main_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("weather", user_id)),
             KeyboardButton(text=get_translation("ip_info", user_id))],
            [KeyboardButton(text=get_translation("bin_iin", user_id)),
             KeyboardButton(text=get_translation("asn", user_id))],
            [KeyboardButton(text=get_translation("whois", user_id)),
             KeyboardButton(text=get_translation("phone", user_id))],
            [KeyboardButton(text=get_translation("mac", user_id)),
             KeyboardButton(text=get_translation("crypto_wallet", user_id))],
            [KeyboardButton(text=get_translation("ssl", user_id)),
             KeyboardButton(text=get_translation("email_breach", user_id))],
            [KeyboardButton(text=get_translation("compress", user_id))],
            [KeyboardButton(text=get_translation("main_menu", user_id))]
        ],
        resize_keyboard=True
    )

def weather_menu_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("weather_check", user_id))],
            [KeyboardButton(text=get_translation("weather_auto", user_id))],
            [KeyboardButton(text="🔙 Назад (Инфо)"), KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )

def back_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Назад (Инфо)"), KeyboardButton(text="🏠 Главное меню")]],
        resize_keyboard=True
    )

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

# ───────────────── Навигация ─────────────────
@info_router.message(lambda msg: msg.text == get_translation("info", msg.from_user.id))
async def enter_info(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("info_menu", user_id=user_id), reply_markup=info_main_kb(user_id))

@info_router.message(F.text == "🔙 Назад (Инфо)")
async def back_to_info_menu(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("info_menu", user_id=user_id), reply_markup=info_main_kb(user_id))

@info_router.message(F.text == "🏠 Главное меню")
async def go_main(message: types.Message, state: FSMContext):
    await state.clear()
    from main import get_main_kb
    user_id = message.from_user.id
    await message.answer(get_translation("main_menu", user_id=user_id), reply_markup=get_main_kb(user_id))

# ==================== ПОГОДА ====================
@info_router.message(lambda msg: msg.text == get_translation("weather", msg.from_user.id))
async def enter_weather_menu(message: types.Message, state: FSMContext):
    await state.clear()
    log_event("Информация", "Погода", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("weather_menu", user_id=user_id), reply_markup=weather_menu_kb(user_id))

@info_router.message(lambda msg: msg.text == get_translation("weather_check", msg.from_user.id))
async def start_weather_check(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("weather_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_city)

@info_router.message(StateFilter(InfoStates.waiting_city), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def get_weather(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    city = message.text.strip()
    if not city:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return

    try:
        async with aiohttp.ClientSession() as session:
            geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1&language=ru&format=json"
            async with session.get(geo_url) as resp:
                geo_data = await resp.json()
                if not geo_data.get("results"):
                    await message.answer(get_translation("weather_error", user_id=user_id))
                    await state.clear()
                    return
                loc = geo_data["results"][0]
                lat, lon = loc["latitude"], loc["longitude"]
                city_name = loc.get("name", city)
                country = loc.get("country", "")

            weather_url = (
                f"https://api.open-meteo.com/v1/forecast"
                f"?latitude={lat}&longitude={lon}"
                f"&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code"
                f"&daily=weather_code,temperature_2m_max,temperature_2m_min,wind_speed_10m_max,relative_humidity_2m_max"
                f"&timezone=auto&forecast_days=7"
            )
            async with session.get(weather_url) as resp:
                data = await resp.json()
                cur = data["current"]
                text = (
                    f"🌍 <b>{city_name}, {country}</b>\n\n"
                    f"<b>━━━ СЕЙЧАС ━━━</b>\n"
                    f"{WEATHER_CODES.get(cur['weather_code'], '❓')}\n"
                    f"🌡 Температура: <b>{cur['temperature_2m']}°C</b>\n"
                    f"💧 Влажность: <b>{cur['relative_humidity_2m']}%</b>\n"
                    f"💨 Ветер: <b>{cur['wind_speed_10m']} м/с</b>\n\n"
                    f"<b>━━━ ПРОГНОЗ НА 7 ДНЕЙ ━━━</b>\n"
                )
                daily = data["daily"]
                for i in range(7):
                    dt = datetime.strptime(daily["time"][i], "%Y-%m-%d")
                    day_name = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"][dt.weekday()]
                    text += (
                        f"\n<b>{day_name} {dt.strftime('%d.%m')}</b> — {WEATHER_CODES.get(daily['weather_code'][i], '❓')}\n"
                        f"🌡 {daily['temperature_2m_min'][i]}°C ... {daily['temperature_2m_max'][i]}°C"
                        f" | 💨 {daily['wind_speed_10m_max'][i]} м/с | 💧 {daily['relative_humidity_2m_max'][i]}%\n"
                    )
                await message.answer(text[:4000], reply_markup=back_kb())
    except Exception as e:
        logger.error(f"Weather error: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    

# ==================== АВТО-ОПОВЕЩЕНИЕ ====================
@info_router.message(lambda msg: msg.text == get_translation("weather_auto", msg.from_user.id))
async def start_auto_weather(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    existing = get_weather_alert(user_id)
    if existing:
        city, time_str, lat, lon, active = existing
        kb = ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text=get_translation("weather_auto_off", user_id))],
                [KeyboardButton(text="🔙 Назад (Инфо)"), KeyboardButton(text="🏠 Главное меню")]
            ],
            resize_keyboard=True
        )
        await message.answer(
            f"🔔 Авто-оповещение включено\n📍 Город: {city}\n⏰ Время: {time_str}\n\nНажмите «Выключить» для отключения.",
            reply_markup=kb
        )
    else:
        await message.answer(get_translation("weather_auto_city_prompt", user_id=user_id), reply_markup=back_kb())
        await state.set_state(InfoStates.waiting_auto_city)

@info_router.message(StateFilter(InfoStates.waiting_auto_city), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def auto_weather_city(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    city = message.text.strip()
    if not city:
        return
    try:
        async with aiohttp.ClientSession() as session:
            geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1&language=ru&format=json"
            async with session.get(geo_url) as resp:
                data = await resp.json()
                if not data.get("results"):
                    await message.answer(get_translation("weather_error", user_id=user_id))
                    return
                loc = data["results"][0]
        await state.update_data(auto_city=loc.get("name", city), auto_lat=loc["latitude"], auto_lon=loc["longitude"])
        await message.answer("⏰ Введите время в формате ЧЧ:ММ (например, 08:00):", reply_markup=back_kb())
        await state.set_state(InfoStates.waiting_auto_time)
    except:
        await message.answer(get_translation("error_general", user_id=user_id))

@info_router.message(StateFilter(InfoStates.waiting_auto_time), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def auto_weather_time(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    time_str = message.text.strip()
    if not time_str:
        return
    data = await state.get_data()
    save_weather_alert(user_id, data["auto_city"], time_str, data["auto_lat"], data["auto_lon"])
    await message.answer(f"✅ Авто-оповещение включено!\n📍 {data['auto_city']}\n⏰ {time_str}", reply_markup=back_kb())
    await state.clear()

@info_router.message(lambda msg: msg.text == get_translation("weather_auto_off", msg.from_user.id))
async def turn_off_auto_weather(message: types.Message):
    user_id = message.from_user.id
    delete_weather_alert(user_id)
    await message.answer("🔕 Авто-оповещение отключено.", reply_markup=back_kb())

# ==================== IP-ПОИСК ====================
@info_router.message(lambda msg: msg.text == get_translation("ip_info", msg.from_user.id))
async def start_ip(message: types.Message, state: FSMContext):
    log_event("Информация", "IP-поиск", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("ip_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_ip)

@info_router.message(StateFilter(InfoStates.waiting_ip), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def get_ip_info(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    ip = message.text.strip()
    if not ip:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return

    url1 = f"https://api.ipapi.is?q={ip}"
    details = []
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url1) as resp:
                data = await resp.json()
                if resp.status == 200 and "ip" in data:
                    details.append(f"🌐 <b>{get_translation('ip_info', user_id)}:</b> {data.get('ip', '—')}")
                    details.append(f"📍 {get_translation('country', user_id)}: {data.get('location', {}).get('country', '—')}")
                    details.append(f"🏙 {get_translation('city', user_id)}: {data.get('location', {}).get('city', '—')}")
                    details.append(f"🏢 {get_translation('isp', user_id)}: {data.get('asn', {}).get('org', '—')}")
                    details.append(f"🔢 ASN: {data.get('asn', {}).get('asn', '—')}")
                    isp_type = data.get('asn', {}).get('type', '—')
                    details.append(f"🏭 {get_translation('type', user_id)}: {isp_type}")
                    sec = []
                    if data.get('is_datacenter'): sec.append("🖥 Хостинг")
                    if data.get('is_proxy'): sec.append("🛡 Прокси")
                    if data.get('is_vpn'): sec.append("🔒 VPN")
                    if data.get('is_tor'): sec.append("🌐 TOR")
                    if data.get('is_abuser'): sec.append("⚠️ Подозрительная активность")
                    if sec:
                        details.append(f"🔍 {get_translation('signs', user_id)}: {', '.join(sec)}")
    except Exception as e:
        logger.error(f"ipapi.is error: {e}")

    url2 = f"https://api.ipinfo.io/lite/{ip}?token={IPINFO_TOKEN}" if IPINFO_TOKEN else f"https://api.ipinfo.io/lite/{ip}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url2) as resp:
                data = await resp.json()
                if resp.status == 200 and "ip" in data:
                    details.append(f"\n📌 <b>{get_translation('additional_info', user_id)} (ipinfo.io):</b>")
                    details.append(f"🏢 {get_translation('company', user_id)}: {data.get('as_name', '—')}")
                    details.append(f"🌍 {get_translation('continent', user_id)}: {data.get('continent', '—')}")
    except Exception as e:
        logger.error(f"ipinfo.io error: {e}")

    if details:
        await message.answer("\n".join(details), reply_markup=back_kb())
    else:
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    await state.clear()

# ==================== BIN/IIN ====================
@info_router.message(lambda msg: msg.text == get_translation("bin_iin", msg.from_user.id))
async def start_bin(message: types.Message, state: FSMContext):
    log_event("Информация", "BIN/IIN", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("bin_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_bin)

@info_router.message(StateFilter(InfoStates.waiting_bin), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def get_bin_info(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    bin_code = message.text.strip()
    if not bin_code.isdigit() or len(bin_code) < 6:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return

    url = f"https://lookup.binlist.net/{bin_code[:6]}"
    headers = {"Accept-Version": "3"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    bank = data.get("bank", {})
                    country = data.get("country", {})
                    text = (
                        f"🏦 <b>BIN/IIN:</b> {bin_code[:6]}\n"
                        f"💳 {get_translation('type', user_id)}: {data.get('type', '—').capitalize()}\n"
                        f"🏷 {get_translation('brand', user_id)}: {data.get('brand', '—')}\n"
                        f"🏦 {get_translation('bank', user_id)}: {bank.get('name', '—')}\n"
                        f"🌍 {get_translation('country', user_id)}: {country.get('name', '—')}\n"
                        f"💎 {get_translation('currency', user_id)}: {country.get('currency', '—')}"
                    )
                    await message.answer(text, reply_markup=back_kb())
                else:
                    await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    except Exception as e:
        logger.error(f"BIN lookup error: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    await state.clear()

# ==================== ASN ====================
@info_router.message(lambda msg: msg.text == get_translation("asn", msg.from_user.id))
async def start_asn(message: types.Message, state: FSMContext):
    log_event("Информация", "ASN", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("asn_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_asn)

@info_router.message(StateFilter(InfoStates.waiting_asn), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def get_asn_info(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    asn = message.text.strip().upper()
    if not asn.startswith("AS"):
        asn = f"AS{asn}"
    url = f"https://api.ipapi.is?q={asn}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                data = await resp.json()
                if resp.status == 200 and "asn" in data:
                    text = (
                        f"🔢 <b>ASN:</b> {data.get('asn', '—')}\n"
                        f"🏢 {get_translation('organization', user_id)}: {data.get('org', '—')}\n"
                        f"🏭 {get_translation('type', user_id)}: {data.get('type', '—')}\n"
                        f"🌐 {get_translation('prefixes', user_id)}: {data.get('prefixes', [])[:3]}"
                    )
                    await message.answer(str(text), reply_markup=back_kb())
                else:
                    await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    except Exception as e:
        logger.error(f"ASN lookup error: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    await state.clear()

# ==================== WHOIS ====================
@info_router.message(lambda msg: msg.text == get_translation("whois", msg.from_user.id))
async def start_whois(message: types.Message, state: FSMContext):
    log_event("Информация", "WHOIS", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("whois_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_domain)

@info_router.message(StateFilter(InfoStates.waiting_domain), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def get_whois(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    domain = message.text.strip()
    if not domain:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    try:
        w = whois.whois(domain)
        text = f"🔍 <b>WHOIS для {domain}</b>\n"
        if w.domain_name:
            text += f"📌 {get_translation('domain', user_id)}: {', '.join(w.domain_name if isinstance(w.domain_name, list) else [w.domain_name])}\n"
        if w.registrar:
            text += f"🏢 {get_translation('registrar', user_id)}: {w.registrar}\n"
        if w.creation_date:
            creation = w.creation_date
            if isinstance(creation, list):
                creation = creation[0]
            text += f"📅 {get_translation('created', user_id)}: {creation}\n"
        if w.expiration_date:
            expiration = w.expiration_date
            if isinstance(expiration, list):
                expiration = expiration[0]
            text += f"⏳ {get_translation('expires', user_id)}: {expiration}\n"
        if w.name_servers:
            text += f"🌐 NS: {', '.join(w.name_servers[:3])}"
        await message.answer(text[:4000], reply_markup=back_kb())
    except Exception as e:
        logger.error(f"WHOIS error: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    await state.clear()

# ==================== ПРОВЕРКА НОМЕРА ====================
@info_router.message(lambda msg: msg.text == get_translation("phone", msg.from_user.id))
async def start_phone(message: types.Message, state: FSMContext):
    log_event("Информация", "Проверка номера", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("phone_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_phone)

@info_router.message(StateFilter(InfoStates.waiting_phone), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def check_phone(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    phone_str = message.text.strip()
    if not phone_str:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    try:
        x = phonenumbers.parse(phone_str, None)
        valid = phonenumbers.is_valid_number(x)
        possible = phonenumbers.is_possible_number(x)
        country = geocoder.description_for_number(x, "ru")
        operator = carrier.name_for_number(x, "ru")
        tzones = timezone.time_zones_for_number(x)
        text = (
            f"📞 <b>{phonenumbers.format_number(x, phonenumbers.PhoneNumberFormat.INTERNATIONAL)}</b>\n"
            f"✅ {get_translation('valid', user_id)}: {'да' if valid else 'нет'}\n"
            f"📍 {get_translation('country', user_id)}: {country or '—'}\n"
            f"📡 {get_translation('operator', user_id)}: {operator or '—'}\n"
            f"🕒 {get_translation('timezone', user_id)}: {', '.join(tzones) if tzones else '—'}\n"
            f"🤔 {get_translation('possible', user_id)}: {'да' if possible else 'нет'}"
        )
        await message.answer(text, reply_markup=back_kb())
    except phonenumbers.NumberParseException:
        await message.answer(get_translation("error_choose_option", user_id=user_id), reply_markup=back_kb())
    await state.clear()

# ==================== СЖАТИЕ ФОТО ====================
@info_router.message(lambda msg: msg.text == get_translation("compress", msg.from_user.id))
async def start_compress(message: types.Message, state: FSMContext):
    log_event("Информация", "Сжатие фото", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("compress_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_compress_quality)

# ИСПРАВЛЕНО: обернули состояние в StateFilter
@info_router.message(StateFilter(InfoStates.waiting_compress_quality), F.photo)
async def receive_photo_for_compress(message: types.Message, state: FSMContext):
    file_id = message.photo[-1].file_id
    await state.update_data(compress_photo_id=file_id)
    user_id = message.from_user.id
    await message.answer(get_translation("compress_quality_prompt", user_id=user_id), reply_markup=back_kb())

@info_router.message(StateFilter(InfoStates.waiting_compress_quality), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def process_compress_quality(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        quality = int(message.text)
        if quality < 1 or quality > 100:
            raise ValueError
    except ValueError:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return

    data = await state.get_data()
    file_id = data.get("compress_photo_id")
    if not file_id:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return

    file = await message.bot.get_file(file_id)
    file_bytes = await message.bot.download_file(file.file_path)
    image = Image.open(io.BytesIO(file_bytes.getvalue()))
    output = io.BytesIO()
    if image.mode in ("RGBA", "P"):
        image = image.convert("RGB")
    image.save(output, format="JPEG", quality=quality)
    output.seek(0)
    size_before = len(file_bytes.getvalue())
    size_after = output.getbuffer().nbytes
    await message.answer_photo(
        BufferedInputFile(output.getvalue(), filename="compressed.jpg"),
        caption=get_translation("compress_success", user_id=user_id).format(
            quality=quality, before=size_before//1024, after=size_after//1024
        )
    )
    await message.answer(get_translation("meme_ready", user_id=user_id), reply_markup=back_kb())
    await state.clear()

# ==================== MAC-адрес ====================
@info_router.message(lambda msg: msg.text == get_translation("mac", msg.from_user.id))
async def start_mac(message: types.Message, state: FSMContext):
    log_event("Информация", "MAC-адрес", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("mac_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_mac)

@info_router.message(StateFilter(InfoStates.waiting_mac), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def get_mac_info(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    mac = message.text.strip().lower()
    if not mac:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    import re
    mac_clean = re.sub(r'[^0-9a-f]', '', mac)
    if len(mac_clean) != 12:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    url = f"https://api.maclookup.app/v2/macs/{mac_clean}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                data = await resp.json()
                if resp.status == 200 and "vendor" in data:
                    vendor = data.get("vendor", get_translation("unknown", user_id))
                    mac_formatted = ':'.join(mac_clean[i:i+2] for i in range(0, 12, 2))
                    text = (
                        f"🔌 <b>{get_translation('mac', user_id)}:</b> {mac_formatted.upper()}\n"
                        f"🏭 {get_translation('manufacturer', user_id)}: {vendor}\n"
                        f"📊 {get_translation('additional_info', user_id)}: {data.get('macPrefix', '—')}"
                    )
                    await message.answer(text, reply_markup=back_kb())
                else:
                    await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    except Exception as e:
        logger.error(f"MAC lookup error: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    await state.clear()

# ==================== Криптокошелёк ====================
@info_router.message(lambda msg: msg.text == get_translation("crypto_wallet", msg.from_user.id))
async def start_crypto_wallet(message: types.Message, state: FSMContext):
    log_event("Информация", "Криптокошелёк", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("crypto_wallet_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_crypto_address)

@info_router.message(StateFilter(InfoStates.waiting_crypto_address), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def get_crypto_wallet_info(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    addr = message.text.strip()
    if not addr:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return

    result = ""
    if addr.startswith("0x"):
        url = f"https://api.ethplorer.io/getAddressInfo/{addr}?apiKey=freekey"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as resp:
                    data = await resp.json()
                    if resp.status == 200 and "address" in data:
                        balance_eth = data.get("ETH", {}).get("balance", 0)
                        result = (
                            f"💰 <b>ETH {get_translation('wallet', user_id)}</b>\n"
                            f"{get_translation('address', user_id)}: <code>{addr[:10]}...</code>\n"
                            f"{get_translation('balance', user_id)}: <b>{balance_eth} ETH</b>\n"
                            f"{get_translation('tokens', user_id)}: {len(data.get('tokens', []))}\n"
                            f"{get_translation('transactions', user_id)}: {data.get('countTxs', '—')}"
                        )
                    else:
                        result = get_translation("error_general", user_id=user_id)
        except Exception as e:
            logger.error(f"ETH wallet error: {e}")
            result = get_translation("error_general", user_id=user_id)
    elif addr.startswith("EQ") or addr.startswith("UQ"):
        url = f"https://toncenter.com/api/v2/getAddressInformation?address={addr}"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as resp:
                    data = await resp.json()
                    if data.get("ok"):
                        info = data["result"]
                        balance_nano = int(info["balance"])
                        balance_ton = balance_nano / 1e9
                        result = (
                            f"💰 <b>TON {get_translation('wallet', user_id)}</b>\n"
                            f"{get_translation('address', user_id)}: <code>{addr[:15]}...</code>\n"
                            f"{get_translation('balance', user_id)}: <b>{balance_ton:.2f} TON</b>\n"
                            f"{get_translation('status', user_id)}: {info.get('status', '—')}"
                        )
                    else:
                        result = get_translation("error_general", user_id=user_id)
        except Exception as e:
            logger.error(f"TON wallet error: {e}")
            result = get_translation("error_general", user_id=user_id)
    else:
        if addr[0] in "13b":
            url = f"https://blockchain.info/rawaddr/{addr}"
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(url) as resp:
                        data = await resp.json()
                        if resp.status == 200 and "address" in data:
                            balance_sat = data.get("final_balance", 0)
                            balance_btc = balance_sat / 1e8
                            result = (
                                f"💰 <b>BTC {get_translation('wallet', user_id)}</b>\n"
                                f"{get_translation('address', user_id)}: <code>{addr[:10]}...</code>\n"
                                f"{get_translation('balance', user_id)}: <b>{balance_btc:.8f} BTC</b>\n"
                                f"{get_translation('transactions', user_id)}: {data.get('n_tx', '—')}"
                            )
                        else:
                            result = get_translation("error_general", user_id=user_id)
            except Exception as e:
                logger.error(f"BTC wallet error: {e}")
                result = get_translation("error_general", user_id=user_id)
        else:
            result = get_translation("error_choose_option", user_id=user_id)

    await message.answer(result, reply_markup=back_kb())
    await state.clear()

# ==================== SSL-сертификат ====================
@info_router.message(lambda msg: msg.text == get_translation("ssl", msg.from_user.id))
async def start_ssl(message: types.Message, state: FSMContext):
    log_event("Информация", "SSL-сертификат", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("ssl_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_ssl_domain)

@info_router.message(StateFilter(InfoStates.waiting_ssl_domain), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def get_ssl_info(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    domain = message.text.strip()
    if not domain:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    domain = domain.replace("https://", "").replace("http://", "").split("/")[0]
    try:
        ctx = ssl.create_default_context()
        def fetch_cert():
            with socket.create_connection((domain, 443), timeout=10) as sock:
                with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                    cert = ssock.getpeercert()
                    return cert
        import asyncio
        cert = await asyncio.get_event_loop().run_in_executor(None, fetch_cert)
        subject = dict(x[0] for x in cert.get("subject", []))
        issuer = dict(x[0] for x in cert.get("issuer", []))
        not_after = cert.get("notAfter")
        not_before = cert.get("notBefore")
        def parse_date(date_str):
            return datetime.strptime(date_str, "%b %d %H:%M:%S %Y %Z")
        expire_date = parse_date(not_after) if not_after else None
        text = (
            f"🔒 <b>{get_translation('ssl', user_id)} для {domain}</b>\n"
            f"📌 CN: {subject.get('commonName', '—')}\n"
            f"🏢 {get_translation('organization', user_id)}: {subject.get('organizationName', '—')}\n"
            f"🔐 {get_translation('issuer', user_id)}: {issuer.get('organizationName', '—')}\n"
            f"📅 {get_translation('valid_from', user_id)}: {not_before}\n"
            f"⏳ {get_translation('expires', user_id)}: {not_after}"
        )
        if expire_date:
            delta = expire_date - datetime.utcnow()
            text += f"\n⌛ {get_translation('days_left', user_id)}: {delta.days}"
        await message.answer(text, reply_markup=back_kb())
    except Exception as e:
        logger.error(f"SSL check error: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    await state.clear()

# ==================== Утечка почты ====================
@info_router.message(lambda msg: msg.text == get_translation("email_breach", msg.from_user.id))
async def start_email_breach(message: types.Message, state: FSMContext):
    log_event("Информация", "Утечка почты", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("email_breach_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(InfoStates.waiting_email)

@info_router.message(StateFilter(InfoStates.waiting_email), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def check_email_breach(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    email = message.text.strip().lower()
    if not email or '@' not in email:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return

    disposable = get_translation("not_checked", user_id)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://disposable.debounce.io/?email={email}") as resp:
                data = await resp.json()
                disposable = get_translation("yes", user_id) if data.get("disposable") else get_translation("no", user_id)
    except Exception:
        pass

    breach_result = get_translation("not_checked", user_id)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://api.xposedornot.com/v1/check-email/{email}") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("status") == "success" and "breaches" in data:
                        breach_list = data["breaches"][0] if data["breaches"] else []
                        breach_result = ", ".join(breach_list[:5]) if breach_list else get_translation("not_found", user_id)
                    else:
                        breach_result = get_translation("not_found", user_id)
                else:
                    breach_result = get_translation("error_general", user_id)
    except Exception:
        breach_result = get_translation("error_general", user_id)

    text = (
        f"📧 <b>{get_translation('email_breach', user_id)}:</b> {email}\n"
        f"🚫 {get_translation('disposable', user_id)}: {disposable}\n"
        f"🔓 {get_translation('breaches', user_id)}: {breach_result}"
    )
    await message.answer(text, reply_markup=back_kb())
    await state.clear()
@info_router.message(lambda msg: msg.text == get_translation("weather_auto", msg.from_user.id))
async def start_auto_weather(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    existing = get_weather_alert(user_id)
    if existing:
        city, time_str, lat, lon, active = existing
        kb = ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text=get_translation("weather_auto_off", user_id))],
                [KeyboardButton(text="🔙 Назад (Инфо)"), KeyboardButton(text="🏠 Главное меню")]
            ],
            resize_keyboard=True
        )
        await message.answer(
            f"🔔 Авто-оповещение включено\n📍 Город: {city}\n⏰ Время: {time_str}\n\nНажмите «Выключить» для отключения.",
            reply_markup=kb
        )
    else:
        await message.answer(
            get_translation("weather_auto_city_prompt", user_id=user_id),
            reply_markup=back_kb()
        )
        await state.set_state(InfoStates.waiting_auto_city)

@info_router.message(StateFilter(InfoStates.waiting_auto_city), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def auto_weather_city(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    city = message.text.strip()
    if not city:
        return
    try:
        async with aiohttp.ClientSession() as session:
            geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1&language=ru&format=json"
            async with session.get(geo_url) as resp:
                geo_data = await resp.json()
                if not geo_data.get("results"):
                    await message.answer(get_translation("weather_error", user_id=user_id))
                    return
                loc = geo_data["results"][0]
                lat = loc["latitude"]
                lon = loc["longitude"]
                city_name = loc.get("name", city)
        await state.update_data(auto_city=city_name, auto_lat=lat, auto_lon=lon)
        await message.answer(
            "⏰ Введите время оповещения в формате ЧЧ:ММ (например, 08:00):",
            reply_markup=back_kb()
        )
        await state.set_state(InfoStates.waiting_auto_time)
    except:
        await message.answer(get_translation("error_general", user_id=user_id))

@info_router.message(StateFilter(InfoStates.waiting_auto_time), ~F.text.in_(["🔙 Назад (Инфо)", "🏠 Главное меню"]))
async def auto_weather_time(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    time_str = message.text.strip()
    if not time_str:
        return
    data = await state.get_data()
    save_weather_alert(user_id, data["auto_city"], time_str, data["auto_lat"], data["auto_lon"])
    await message.answer(
        f"✅ Авто-оповещение включено!\n📍 {data['auto_city']}\n⏰ {time_str}",
        reply_markup=back_kb()
    )
    await state.clear()

@info_router.message(lambda msg: msg.text == get_translation("weather_auto_off", msg.from_user.id))
async def turn_off_auto_weather(message: types.Message):
    user_id = message.from_user.id
    delete_weather_alert(user_id)
    await message.answer("🔕 Авто-оповещение отключено.", reply_markup=back_kb())