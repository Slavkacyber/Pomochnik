import os
import json
import hashlib
import asyncio
import logging
import aiohttp
from datetime import datetime, timedelta
from aiogram import types, Router, F
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.types import LabeledPrice, PreCheckoutQuery, SuccessfulPayment
from translate import get_translation
from db import get_subscription, set_subscription

logger = logging.getLogger(__name__)

pay_router = Router()

# ========== НАСТРОЙКИ ==========
CRYSTAL_LOGIN = os.getenv("CRYSTAL_LOGIN", "")
CRYSTAL_SECRET = os.getenv("CRYSTAL_SECRET", "")

crystal_available = bool(CRYSTAL_LOGIN and CRYSTAL_SECRET)
stars_available = True

# ========== LAVA.TOP ==========
LAVA_API_KEY = "VeyUTGcf2sVczgflTcUojwxbwlo9F1Mucx1zyy41Ubf4S9uIOTqMz2cZQR7OuTvH"
LAVA_SHOP_ID = "845685615"  # замени на свой после регистрации кассы

async def create_lava_invoice(amount: int, order_id: str) -> str | None:
    """Создаёт ссылку на оплату через Lava.top"""
    url = "https://gate.lava.top/api/invoice/create"
    headers = {
        "Authorization": LAVA_API_KEY,
        "Content-Type": "application/json"
    }
    body = {
        "amount": amount,
        "orderId": order_id,
        "shopId": LAVA_SHOP_ID,
        "currency": "RUB",
        "comment": "Подписка на бота 30 дней"
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, headers=headers, json=body) as resp:
                text = await resp.text()
                logger.info(f"Lava response: {resp.status} {text}")
                if resp.status == 200:
                    data = json.loads(text)
                    return data.get("data", {}).get("url") or data.get("url")
                else:
                    logger.error(f"Lava error: {resp.status} {text}")
                    return None
    except Exception as e:
        logger.error(f"Lava network error: {e}")
        return None


async def check_lava_invoice(order_id: str) -> bool:
    """Проверяет статус платежа Lava.top"""
    url = "https://gate.lava.top/api/invoice/status"
    headers = {
        "Authorization": LAVA_API_KEY,
        "Content-Type": "application/json"
    }
    body = {
        "orderId": order_id,
        "shopId": LAVA_SHOP_ID
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, headers=headers, json=body) as resp:
                text = await resp.text()
                logger.info(f"Lava check response: {resp.status} {text}")
                if resp.status == 200:
                    data = json.loads(text)
                    status = data.get("data", {}).get("status") or data.get("status")
                    return status in ["paid", "success", "completed"]
    except Exception as e:
        logger.error(f"Lava check error: {e}")
    return False

# ========== CRYSTAL PAY ==========
class CrystalPay:
    def __init__(self, login: str, secret: str):
        self.login = login
        self.secret = secret
        self.base_url = "https://api.crystalpay.io/v2"

    async def create_invoice(self, amount: int, lifetime: int = 10) -> tuple[str, str] | None:
        sign_string = f"{self.login}:{self.secret}:{amount}:RUB:{lifetime}:purchase"
        auth_sign = hashlib.sha256(sign_string.encode()).hexdigest()
        body = {
            "auth_login": self.login,
            "auth_secret": self.secret,
            "amount": amount,
            "amount_currency": "RUB",
            "lifetime": lifetime,
            "type": "purchase",
            "auth_sign": auth_sign
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(f"{self.base_url}/invoice/create/", json=body) as resp:
                    data = await resp.json()
                    if data.get("error") is False and data.get("url"):
                        return data["url"], data["id"]
                    else:
                        logger.error(f"Crystal create error: {data}")
                        return None
        except Exception as e:
            logger.error(f"Crystal network error: {e}")
            return None

    async def check_invoice(self, invoice_id: str) -> bool:
        sign_string = f"{self.login}:{self.secret}:{invoice_id}"
        auth_sign = hashlib.sha256(sign_string.encode()).hexdigest()
        body = {
            "auth_login": self.login,
            "auth_secret": self.secret,
            "id": invoice_id,
            "auth_sign": auth_sign
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(f"{self.base_url}/invoice/info/", json=body) as resp:
                    data = await resp.json()
                    if data.get("error") is False:
                        return data.get("state") == "payed"
                    else:
                        logger.error(f"Crystal check error: {data}")
                        return False
        except Exception as e:
            logger.error(f"Crystal check error: {e}")
            return False

# ========== TELEGRAM STARS ==========
class TelegramStars:
    async def create_invoice(self, message: types.Message, amount: int, payload: str) -> bool:
        prices = [LabeledPrice(label="Подписка на месяц", amount=amount)]
        try:
            await message.bot.send_invoice(
                chat_id=message.chat.id,
                title="Подписка на бота",
                description="Доступ ко всем функциям на 30 дней",
                payload=payload,
                currency="XTR",
                prices=prices,
                provider_token="",
                start_parameter="subscription"
            )
            return True
        except Exception as e:
            logger.error(f"Stars invoice error: {e}")
            return False

crystal = CrystalPay(CRYSTAL_LOGIN, CRYSTAL_SECRET) if crystal_available else None
stars = TelegramStars() if stars_available else None

# ========== КЛАВИАТУРЫ ==========
def payment_choice_kb(user_id: int):
    kb = []
    if crystal_available:
        kb.append([KeyboardButton(text=get_translation("payment_crystal", user_id))])
    if stars_available:
        kb.append([KeyboardButton(text=get_translation("payment_stars", user_id))])
    kb.append([KeyboardButton(text=get_translation("payment_lava", user_id))])
    kb.append([KeyboardButton(text=get_translation("payment_yoomoney", user_id))])  # новая кнопка
    kb.append([KeyboardButton(text=get_translation("main_menu", user_id))])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def check_payment_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=get_translation("check_payment", user_id))],
                  [KeyboardButton(text=get_translation("main_menu", user_id))]],
        resize_keyboard=True
    )

def back_to_main_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=get_translation("back", user_id)),
                   KeyboardButton(text=get_translation("main_menu", user_id))]],
        resize_keyboard=True
    )

# ========== ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ ==========
async def activate_subscription(user_id: int, days: int = 30) -> str:
    """Активирует подписку и возвращает дату окончания"""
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
    return new_exp.strftime("%d.%m.%Y %H:%M")

# ========== ОБРАБОТЧИКИ ==========
@pay_router.message(lambda msg: msg.text == get_translation("buy_subscription", msg.from_user.id))
async def choose_payment_method(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await message.answer(get_translation("payment_choice", user_id=user_id), reply_markup=payment_choice_kb(user_id))

@pay_router.message(lambda msg: msg.text == get_translation("payment_crystal", msg.from_user.id))
async def pay_with_crystal(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if not crystal:
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=payment_choice_kb(user_id))
        return
    await message.answer(get_translation("creating_invoice", user_id=user_id))
    result = await crystal.create_invoice(amount=99, lifetime=10)
    if result:
        url, invoice_id = result
        await state.update_data(invoice_id=invoice_id, payment_system="crystal")
        await message.answer(
            get_translation("crystal_invoice", user_id=user_id).format(url=url),
            reply_markup=check_payment_kb(user_id)
        )
    else:
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=payment_choice_kb(user_id))

@pay_router.message(lambda msg: msg.text == get_translation("payment_stars", msg.from_user.id))
async def pay_with_stars(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if not stars:
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=payment_choice_kb(user_id))
        return
    payload = f"sub_{message.from_user.id}_{int(asyncio.get_event_loop().time())}"
    await state.update_data(stars_payload=payload, payment_system="stars")
    success = await stars.create_invoice(message, amount=99, payload=payload)
    if not success:
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=payment_choice_kb(user_id))

# ========== LAVA.TOP ==========
@pay_router.message(lambda msg: msg.text == get_translation("payment_lava", msg.from_user.id))
async def pay_with_lava(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    order_id = f"sub_{user_id}_{int(asyncio.get_event_loop().time())}"
    
    await message.answer(get_translation("creating_invoice", user_id=user_id))
    url = await create_lava_invoice(amount=99, order_id=order_id)
    
    if url:
        await state.update_data(lava_order_id=order_id, payment_system="lava")
        await message.answer(
            get_translation("lava_invoice", user_id=user_id).format(url=url),
            reply_markup=check_payment_kb(user_id)
        )
    else:
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=payment_choice_kb(user_id))

@pay_router.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    await pre_checkout_query.answer(ok=True)

@pay_router.message(F.successful_payment)
async def process_stars_payment(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    expires = await activate_subscription(user_id)
    await message.answer(
        get_translation("payment_success", user_id=user_id) + f"\n📅 Подписка до: {expires}",
        reply_markup=back_to_main_kb(user_id)
    )
    await state.clear()

@pay_router.message(lambda msg: msg.text == get_translation("check_payment", msg.from_user.id))
async def manual_check(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    data = await state.get_data()
    sys_name = data.get("payment_system")

    if sys_name == "stars":
        await message.answer(get_translation("stars_auto_check", user_id=user_id), reply_markup=back_to_main_kb(user_id))
        return

    if sys_name == "lava":
        order_id = data.get("lava_order_id")
        if not order_id:
            await message.answer(get_translation("no_active_invoice", user_id=user_id), reply_markup=back_to_main_kb(user_id))
            return
        await message.answer(get_translation("checking_payment", user_id=user_id))
        if await check_lava_invoice(order_id):
            expires = await activate_subscription(user_id)
            await message.answer(
                get_translation("payment_success", user_id=user_id) + f"\n📅 Подписка до: {expires}",
                reply_markup=back_to_main_kb(user_id)
            )
            await state.clear()
        else:
            await message.answer(get_translation("payment_pending", user_id=user_id))
        return

    if sys_name == "crystal":
        invoice_id = data.get("invoice_id")
        if not invoice_id:
            await message.answer(get_translation("no_active_invoice", user_id=user_id), reply_markup=back_to_main_kb(user_id))
            return
        await message.answer(get_translation("checking_payment", user_id=user_id))
        if await crystal.check_invoice(invoice_id):
            expires = await activate_subscription(user_id)
            await message.answer(
                get_translation("payment_success", user_id=user_id) + f"\n📅 Подписка до: {expires}",
                reply_markup=back_to_main_kb(user_id)
            )
            await state.clear()
        else:
            await message.answer(get_translation("payment_pending", user_id=user_id))
        return

    await message.answer(get_translation("no_active_invoice", user_id=user_id), reply_markup=back_to_main_kb(user_id))
# ========== ЮKASSA ==========
YOOKASSA_SHOP_ID = "1376424"
YOOKASSA_SECRET_KEY = "live_xkCxGFiIY0dHljHm6tsScwGMKsimnBircUpzAq7nHN8"
YOOKASSA_API_URL = "https://api.yookassa.ru/v3/payments"

async def create_yookassa_payment(amount: int, order_id: str, return_url: str = "https://t.me/Tool_Angel_bot") -> str | None:
    """Создаёт платёж через ЮKassa и возвращает ссылку на оплату"""
    headers = {
        "Content-Type": "application/json",
        "Idempotence-Key": order_id
    }
    auth = (YOOKASSA_SHOP_ID, YOOKASSA_SECRET_KEY)
    body = {
        "amount": {
            "value": f"{amount}.00",
            "currency": "RUB"
        },
        "confirmation": {
            "type": "redirect",
            "return_url": return_url
        },
        "capture": True,
        "description": f"Подписка на бота Tool Angel Bot (30 дней)"
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(YOOKASSA_API_URL, headers=headers, auth=aiohttp.BasicAuth(*auth), json=body) as resp:
                data = await resp.json()
                logger.info(f"YooKassa response: {resp.status} {data}")
                if resp.status in [200, 201]:
                    return data.get("confirmation", {}).get("confirmation_url")
                else:
                    logger.error(f"YooKassa error: {data}")
                    return None
    except Exception as e:
        logger.error(f"YooKassa network error: {e}")
        return None

async def check_yookassa_payment(payment_id: str) -> bool:
    """Проверяет статус платежа ЮKassa"""
    url = f"{YOOKASSA_API_URL}/{payment_id}"
    auth = (YOOKASSA_SHOP_ID, YOOKASSA_SECRET_KEY)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, auth=aiohttp.BasicAuth(*auth)) as resp:
                data = await resp.json()
                if resp.status == 200:
                    return data.get("status") == "succeeded"
    except Exception as e:
        logger.error(f"YooKassa check error: {e}")
    return False

@pay_router.message(lambda msg: msg.text == get_translation("payment_yoomoney", msg.from_user.id))
async def pay_with_yookassa(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    order_id = f"sub_{user_id}_{int(asyncio.get_event_loop().time())}"

    await message.answer(get_translation("creating_invoice", user_id=user_id))
    url = await create_yookassa_payment(amount=99, order_id=order_id)

    if url:
        await state.update_data(yookassa_payment_id=order_id, payment_system="yookassa")
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="💳 Оплатить 99₽", url=url)]
            ]
        )
        await message.answer(
            get_translation("yoomoney_invoice", user_id=user_id),
            parse_mode="HTML",
            reply_markup=kb
        )
        await message.answer(
            get_translation("check_payment_hint", user_id=user_id),
            reply_markup=check_payment_kb(user_id)
        )
    else:
        await message.answer(
            get_translation("error_general", user_id=user_id),
            reply_markup=payment_choice_kb(user_id)
        )