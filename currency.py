import json
import re
import logging
from typing import Optional
from datetime import datetime
from urllib.parse import quote

import aiohttp
from aiogram import types, Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.types import BufferedInputFile

from db import log_event
from translate import get_translation

logger = logging.getLogger(__name__)

currency_router = Router()

class CurrencyStates(StatesGroup):
    waiting_for_crypto_search = State()
    choosing_fiat_category = State()
    choosing_fiat_from = State()
    choosing_fiat_to_category = State()
    choosing_fiat_to = State()
    fiat_amount = State()
    choosing_crypto_category = State()
    choosing_crypto_from = State()
    choosing_crypto_to_category = State()
    choosing_crypto_to = State()
    crypto_amount = State()
    choosing_search_result = State()

# --- Полные словари валют (без изменений) ---
FIAT_CURRENCIES = {
    "USD": "🇺🇸 Доллар США", "EUR": "🇪🇺 Евро", "JPY": "🇯🇵 Иена", "GBP": "🇬🇧 Фунт стерлингов",
    "CHF": "🇨🇭 Швейцарский франк", "CNY": "🇨🇳 Китайский юань", "RUB": "🇷🇺 Российский рубль",
    "BYN": "🇧🇾 Белорусский рубль", "UAH": "🇺🇦 Украинская гривна", "KZT": "🇰🇿 Казахстанский тенге",
    "UZS": "🇺🇿 Узбекский сум", "AZN": "🇦🇿 Азербайджанский манат", "AMD": "🇦🇲 Армянский драм",
    "GEL": "🇬🇪 Грузинский лари", "MDL": "🇲🇩 Молдавский лей", "KGS": "🇰🇬 Киргизский сом",
    "TJS": "🇹🇯 Таджикский сомони", "TMT": "🇹🇲 Туркменский манат",
    "SEK": "🇸🇪 Шведская крона", "NOK": "🇳🇴 Норвежская крона", "DKK": "🇩🇰 Датская крона",
    "ISK": "🇮🇸 Исландская крона", "PLN": "🇵🇱 Польский злотый", "CZK": "🇨🇿 Чешская крона",
    "HUF": "🇭🇺 Венгерский форинт", "RON": "🇷🇴 Румынский лей", "BGN": "🇧🇬 Болгарский лев",
    "RSD": "🇷🇸 Сербский динар", "HRK": "🇭🇷 Хорватская куна", "ALL": "🇦🇱 Албанский лек",
    "MKD": "🇲🇰 Македонский денар", "BAM": "🇧🇦 Боснийская марка",
    "INR": "🇮🇳 Индийская рупия", "KRW": "🇰🇷 Южнокорейская вона", "SGD": "🇸🇬 Сингапурский доллар",
    "HKD": "🇭🇰 Гонконгский доллар", "TWD": "🇹🇼 Тайваньский доллар", "THB": "🇹🇭 Таиландский бат",
    "MYR": "🇲🇾 Малайзийский ринггит", "IDR": "🇮🇩 Индонезийская рупия", "PHP": "🇵🇭 Филиппинское песо",
    "VND": "🇻🇳 Вьетнамский донг", "BDT": "🇧🇩 Бангладешская така", "PKR": "🇵🇰 Пакистанская рупия",
    "LKR": "🇱🇰 Шри-ланкийская рупия", "NPR": "🇳🇵 Непальская рупия",
    "AED": "🇦🇪 Дирхам ОАЭ", "SAR": "🇸🇦 Саудовский риял", "QAR": "🇶🇦 Катарский риал",
    "KWD": "🇰🇼 Кувейтский динар", "BHD": "🇧🇭 Бахрейнский динар", "OMR": "🇴🇲 Оманский риал",
    "ILS": "🇮🇱 Израильский шекель", "TRY": "🇹🇷 Турецкая лира", "IRR": "🇮🇷 Иранский риал",
    "IQD": "🇮🇶 Иракский динар", "EGP": "🇪🇬 Египетский фунт", "JOD": "🇯🇴 Иорданский динар",
    "LBP": "🇱🇧 Ливанский фунт",
    "CAD": "🇨🇦 Канадский доллар", "MXN": "🇲🇽 Мексиканское песо", "BRL": "🇧🇷 Бразильский реал",
    "ARS": "🇦🇷 Аргентинское песо", "CLP": "🇨🇱 Чилийское песо", "COP": "🇨🇴 Колумбийское песо",
    "PEN": "🇵🇪 Перуанский соль", "UYU": "🇺🇾 Уругвайское песо", "VES": "🇻🇪 Венесуэльский боливар",
    "BOB": "🇧🇴 Боливийский боливиано", "PYG": "🇵🇾 Парагвайский гуарани",
    "DOP": "🇩🇴 Доминиканское песо", "CRC": "🇨🇷 Костариканский колон", "GTQ": "🇬🇹 Гватемальский кетсаль",
    "JMD": "🇯🇲 Ямайский доллар",
    "ZAR": "🇿🇦 Южноафриканский рэнд", "NGN": "🇳🇬 Нигерийская найра", "KES": "🇰🇪 Кенийский шиллинг",
    "GHS": "🇬🇭 Ганский седи", "TZS": "🇹🇿 Танзанийский шиллинг", "UGX": "🇺🇬 Угандийский шиллинг",
    "MAD": "🇲🇦 Марокканский дирхам", "DZD": "🇩🇿 Алжирский динар", "TND": "🇹🇳 Тунисский динар",
    "XOF": " Западноафриканский франк (BCEAO)", "XAF": " Центральноафриканский франк (BEAC)",
    "ETB": "🇪🇹 Эфиопский быр", "AOA": "🇦🇴 Ангольская кванза", "ZMW": "🇿🇲 Замбийская квача",
    "AUD": "🇦🇺 Австралийский доллар", "NZD": "🇳🇿 Новозеландский доллар", "FJD": "🇫🇯 Фиджийский доллар",
    "PGK": "🇵🇬 Папуа-Новая Гвинея кина"
}

CRYPTO_CURRENCIES = {
    "bitcoin": "₿ Bitcoin (BTC)", "ethereum": "Ξ Ethereum (ETH)", "tether": "₮ Tether (USDT)",
    "binancecoin": "BNB (BNB)", "solana": "SOL Solana (SOL)", "ripple": "XRP (XRP)",
    "usd-coin": "USDC (USDC)", "staked-ether": "stETH (Lido Staked ETH)", "cardano": "ADA Cardano (ADA)",
    "dogecoin": "Ð Dogecoin (DOGE)", "dai": "DAI (DAI)", "frax": "FRAX (FRAX)",
    "true-usd": "TUSD (TrueUSD)", "paxos-standard": "PAX (Paxos Standard)",
    "gemini-dollar": "GUSD (Gemini Dollar)", "liquity-usd": "LUSD (Liquity USD)",
    "usdd": "USDD (USDD)", "first-digital-usd": "FDUSD (First Digital USD)",
    "uniswap": "UNI Uniswap (UNI)", "aave": "AAVE (AAVE)", "maker": "MKR Maker (MKR)",
    "compound": "COMP Compound (COMP)", "sushi": "SUSHI SushiSwap (SUSHI)",
    "curve-dao-token": "CRV Curve DAO (CRV)", "pancakeswap": "CAKE PancakeSwap (CAKE)",
    "balancer": "BAL Balancer (BAL)", "yearn-finance": "YFI yearn.finance (YFI)",
    "convex-finance": "CVX Convex Finance (CVX)", "avalanche-2": "AVAX Avalanche (AVAX)",
    "polkadot": "DOT Polkadot (DOT)", "cosmos": "ATOM Cosmos (ATOM)", "near": "NEAR Protocol (NEAR)",
    "algorand": "ALGO Algorand (ALGO)", "tezos": "XTZ Tezos (XTZ)", "eos": "EOS (EOS)",
    "fantom": "FTM Fantom (FTM)", "vechain": "VET VeChain (VET)", "hedera-hashgraph": "HBAR Hedera (HBAR)",
    "polygon-ecosystem-token": "POL Polygon (POL)", "arbitrum": "ARB Arbitrum (ARB)",
    "optimism": "OP Optimism (OP)", "immutable-x": "IMX Immutable X (IMX)", "loopring": "LRC Loopring (LRC)",
    "zksync": "ZK ZKsync (ZK)", "shiba-inu": "🐕 Shiba Inu (SHIB)", "pepe": "🐸 Pepe (PEPE)",
    "floki": "🐶 Floki (FLOKI)", "bonk": "🐕 Bonk (BONK)", "dogwifcoin": "🧢 dogwifhat (WIF)",
    "book-of-meme": "📕 BOME (BOOK OF MEME)", "the-sandbox": "SAND The Sandbox (SAND)",
    "decentraland": "MANA Decentraland (MANA)", "axie-infinity": "AXS Axie Infinity (AXS)",
    "enjin-coin": "ENJ Enjin Coin (ENJ)", "gala": "GALA Gala (GALA)", "illuvium": "ILV Illuvium (ILV)",
    "crypto-com-chain": "CRO Cronos (CRO)", "okb": "OKB (OKB)", "kucoin-shares": "KCS KuCoin Token (KCS)",
    "huobi-token": "HT Huobi Token (HT)", "gatechain-token": "GT GateToken (GT)",
    "monero": "🔒 Monero (XMR)", "zcash": "🛡️ Zcash (ZEC)", "dash": "Dash (DASH)",
    "horizen": "ZEN Horizen (ZEN)", "chainlink": "LINK Chainlink (LINK)", "stellar": "XLM Stellar (XLM)",
    "litecoin": "LTC Litecoin (LTC)", "bitcoin-cash": "BCH Bitcoin Cash (BCH)",
    "filecoin": "FIL Filecoin (FIL)", "internet-computer": "ICP Internet Computer (ICP)",
    "aptos": "APT Aptos (APT)", "sui": "SUI Sui (SUI)", "injective": "INJ Injective (INJ)",
    "theta": "THETA Theta Network (THETA)", "apecoin": "APE ApeCoin (APE)",
    "worldcoin": "WLD Worldcoin (WLD)", "celestia": "TIA Celestia (TIA)",
    "mantle": "MNT Mantle (MNT)", "render-token": "RENDER Render (RENDER)",
    "fetch-ai": "FET Fetch.ai (FET)", "singularitynet": "AGIX SingularityNET (AGIX)",
    "ocean-protocol": "OCEAN Ocean Protocol (OCEAN)", "toncoin": "💎 Toncoin (TON)",
    "notcoin": "🔘 Notcoin (NOT)", "gram": "💎 Gram (GRM) – если доступен"
}

FIAT_CATEGORIES = {
    "🌍 Основные": ["USD", "EUR", "JPY", "GBP", "CHF", "CNY", "RUB"],
    "🇪🇺 СНГ": ["BYN", "UAH", "KZT", "UZS", "AZN", "AMD", "GEL", "MDL", "KGS", "TJS", "TMT"],
    "🇪🇺 Европа": ["SEK", "NOK", "DKK", "ISK", "PLN", "CZK", "HUF", "RON", "BGN", "RSD", "HRK", "ALL", "MKD", "BAM"],
    "🇦🇸 Азия": ["INR", "KRW", "SGD", "HKD", "TWD", "THB", "MYR", "IDR", "PHP", "VND", "BDT", "PKR", "LKR", "NPR"],
    "🌍 Ближний Восток": ["AED", "SAR", "QAR", "KWD", "BHD", "OMR", "ILS", "TRY", "IRR", "IQD", "EGP", "JOD", "LBP"],
    "🌎 Америка": ["CAD", "MXN", "BRL", "ARS", "CLP", "COP", "PEN", "UYU", "VES", "BOB", "PYG", "DOP", "CRC", "GTQ", "JMD"],
    "🌍 Африка": ["ZAR", "NGN", "KES", "GHS", "TZS", "UGX", "MAD", "DZD", "TND", "XOF", "XAF", "ETB", "AOA", "ZMW"],
    "🌏 Океания": ["AUD", "NZD", "FJD", "PGK"]
}

CRYPTO_CATEGORIES = {
    "🔥 Топ-10": ["bitcoin", "ethereum", "tether", "binancecoin", "solana", "ripple", "usd-coin", "staked-ether", "cardano", "dogecoin"],
    "💵 Стейблкоины": ["dai", "frax", "true-usd", "paxos-standard", "gemini-dollar", "liquity-usd", "usdd", "first-digital-usd"],
    "🏦 DeFi": ["uniswap", "aave", "maker", "compound", "sushi", "curve-dao-token", "pancakeswap", "balancer", "yearn-finance", "convex-finance"],
    "⛓️ Layer 1": ["avalanche-2", "polkadot", "cosmos", "near", "algorand", "tezos", "eos", "fantom", "vechain", "hedera-hashgraph"],
    "⚡ Layer 2": ["polygon-ecosystem-token", "arbitrum", "optimism", "immutable-x", "loopring", "zksync"],
    "🐕 Мемкоины": ["shiba-inu", "pepe", "floki", "bonk", "dogwifcoin", "book-of-meme"],
    "🎮 Metaverse/Игры": ["the-sandbox", "decentraland", "axie-infinity", "enjin-coin", "gala", "illuvium"],
    "🏢 Биржи": ["crypto-com-chain", "okb", "kucoin-shares", "huobi-token", "gatechain-token"],
    "🔒 Приватность": ["monero", "zcash", "dash", "horizen"],
    "💎 Другие": ["chainlink", "stellar", "litecoin", "bitcoin-cash", "filecoin", "internet-computer", "aptos", "sui", "injective", "theta", "apecoin", "worldcoin", "celestia", "mantle", "render-token", "fetch-ai", "singularitynet", "ocean-protocol"],
    "💎 TON": ["toncoin", "notcoin", "gram"]
}

def get_crypto_name(coin_id: str) -> Optional[str]:
    return CRYPTO_CURRENCIES.get(coin_id)

def get_fiat_name(code: str) -> Optional[str]:
    return FIAT_CURRENCIES.get(code)

# --- Переведённые клавиатуры ---
def main_currency_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("currency_fiat", user_id)),
             KeyboardButton(text=get_translation("crypto_converter", user_id))],
            [KeyboardButton(text=get_translation("top_10", user_id)),
             KeyboardButton(text=get_translation("search_crypto", user_id))],
            [KeyboardButton(text=get_translation("main_menu", user_id))]
        ],
        resize_keyboard=True
    )

def back_to_currency_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("back", user_id)),
             KeyboardButton(text=get_translation("main_menu", user_id))]
        ],
        resize_keyboard=True
    )

# --- API функции (без изменений) ---
async def get_exchange_rate(from_currency: str, to_currency: str) -> Optional[float]:
    url = f"https://api.exchangerate-api.com/v4/latest/{from_currency}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["rates"].get(to_currency)
    except Exception as e:
        logger.error(f"Ошибка получения курса валют: {e}")
    return None

async def get_crypto_price(coin_id: str, vs_currency: str = "usd") -> Optional[float]:
    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {"ids": coin_id, "vs_currencies": vs_currency}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get(coin_id, {}).get(vs_currency)
    except Exception as e:
        logger.error(f"Ошибка получения цены крипты: {e}")
    return None

async def get_top_crypto_prices() -> str:
    top_ids = [
        "bitcoin", "ethereum", "tether", "binancecoin", "solana",
        "ripple", "usd-coin", "staked-ether", "cardano", "dogecoin"
    ]
    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {"ids": ",".join(top_ids), "vs_currencies": "usd"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    text = "📊 <b>Топ-10 криптовалют (USD):</b>\n\n"
                    for coin_id in top_ids:
                        name = CRYPTO_CURRENCIES.get(coin_id, coin_id)
                        price = data.get(coin_id, {}).get("usd")
                        if isinstance(price, (int, float)):
                            text += f"{name}: <b>${price:,.2f}</b>\n"
                        else:
                            text += f"{name}: N/A\n"
                    text += f"\n🕒 Обновлено: {datetime.now().strftime('%H:%M')}"
                    return text
    except Exception as e:
        logger.error(f"Ошибка получения топ-10: {e}")
    return "❌ Не удалось получить данные"

async def get_crypto_chart_data(coin_id: str, days: int = 7):
    url = f"https://api.coingecko.com/api/v3/coins/{coin_id}/market_chart"
    params = {"vs_currency": "usd", "days": days}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    prices = data.get("prices", [])
                    return [(p[0]/1000, p[1]) for p in prices]
    except Exception as e:
        logger.error(f"Ошибка получения истории {coin_id}: {e}")
    return []

def generate_chart_url(coin_name: str, prices: list, period_label: str) -> Optional[str]:
    if not prices or len(prices) < 2:
        return None
    labels = []
    values = []
    total_seconds = prices[-1][0] - prices[0][0]
    total_days = total_seconds / 86400
    for ts, price in prices:
        dt = datetime.fromtimestamp(ts)
        if total_days <= 1:
            labels.append(dt.strftime('%H:%M'))
        elif total_days <= 30:
            labels.append(dt.strftime('%d.%m'))
        else:
            labels.append(dt.strftime('%d.%m.%y'))
        values.append(price)
    chart_config = {
        "type": "line",
        "data": {
            "labels": labels,
            "datasets": [{
                "label": f"{coin_name} USD",
                "data": values,
                "borderColor": "#2E86AB",
                "backgroundColor": "rgba(46,134,171,0.1)",
                "fill": True
            }]
        },
        "options": {
            "title": {
                "display": True,
                "text": f"{coin_name} – Цена за {period_label}"
            },
            "scales": {
                "xAxes": [{"ticks": {"maxRotation": 45}}]
            }
        }
    }
    config_json = json.dumps(chart_config)
    config_encoded = quote(config_json)
    return f"https://quickchart.io/chart?c={config_encoded}&w=800&h=400"

async def download_image_bytes(url: str) -> Optional[bytes]:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                if resp.status == 200:
                    return await resp.read()
    except Exception as e:
        logger.error(f"Ошибка скачивания графика: {e}")
    return None

# --- Обработчики (все фильтры состояний исправлены) ---
@currency_router.message(lambda msg: msg.text == get_translation("currency", msg.from_user.id))
async def enter_currency(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("currency_menu", user_id=user_id),
                         reply_markup=main_currency_kb(user_id))

@currency_router.message(lambda msg: msg.text == get_translation("back", msg.from_user.id))
async def simple_back(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await state.clear()
    await message.answer(get_translation("currency_menu", user_id=user_id),
                         reply_markup=main_currency_kb(user_id))

@currency_router.message(lambda msg: msg.text == get_translation("main_menu", msg.from_user.id))
async def go_main(message: types.Message, state: FSMContext):
    await state.clear()
    from main import get_main_kb
    await message.answer(get_translation("main_menu", user_id=message.from_user.id),
                         reply_markup=get_main_kb(message.from_user.id))

@currency_router.message(lambda msg: msg.text == get_translation("currency_fiat", msg.from_user.id))
async def start_fiat_converter(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    log_event("Валюты и крипта", "Конвертер валют", user_id)
    buttons = [[KeyboardButton(text=cat)] for cat in FIAT_CATEGORIES]
    buttons.append([KeyboardButton(text=get_translation("back", user_id)),
                    KeyboardButton(text=get_translation("main_menu", user_id))])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await message.answer(get_translation("choose_fiat_category", user_id=user_id), reply_markup=kb)
    await state.set_state(CurrencyStates.choosing_fiat_category)

@currency_router.message(StateFilter(CurrencyStates.choosing_fiat_category))
async def fiat_category_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    cat = message.text
    if cat not in FIAT_CATEGORIES:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    codes = FIAT_CATEGORIES[cat]
    buttons = []
    for i in range(0, len(codes), 2):
        row = [KeyboardButton(text=FIAT_CURRENCIES[c]) for c in codes[i:i+2]]
        buttons.append(row)
    buttons.append([KeyboardButton(text=get_translation("back", user_id)),
                    KeyboardButton(text=get_translation("main_menu", user_id))])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await state.update_data(fiat_choices=codes, fiat_category=cat)
    await message.answer(get_translation("choose_fiat_source", user_id=user_id), reply_markup=kb)
    await state.set_state(CurrencyStates.choosing_fiat_from)

@currency_router.message(StateFilter(CurrencyStates.choosing_fiat_from))
async def fiat_from_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    data = await state.get_data()
    codes = data["fiat_choices"]
    selected = None
    for code in codes:
        if FIAT_CURRENCIES[code] == message.text:
            selected = code
            break
    if not selected:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(from_currency=selected)
    buttons = [[KeyboardButton(text=cat)] for cat in FIAT_CATEGORIES]
    buttons.append([KeyboardButton(text=get_translation("back", user_id)),
                    KeyboardButton(text=get_translation("main_menu", user_id))])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await message.answer(get_translation("choose_fiat_target_category", user_id=user_id).format(
        from_currency=FIAT_CURRENCIES[selected]), reply_markup=kb)
    await state.set_state(CurrencyStates.choosing_fiat_to_category)

@currency_router.message(StateFilter(CurrencyStates.choosing_fiat_to_category))
async def fiat_to_category_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    cat = message.text
    if cat not in FIAT_CATEGORIES:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    codes = FIAT_CATEGORIES[cat]
    buttons = []
    for i in range(0, len(codes), 2):
        row = [KeyboardButton(text=FIAT_CURRENCIES[c]) for c in codes[i:i+2]]
        buttons.append(row)
    buttons.append([KeyboardButton(text=get_translation("back", user_id)),
                    KeyboardButton(text=get_translation("main_menu", user_id))])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await state.update_data(to_choices=codes)
    await message.answer(get_translation("choose_fiat_target", user_id=user_id), reply_markup=kb)
    await state.set_state(CurrencyStates.choosing_fiat_to)

@currency_router.message(StateFilter(CurrencyStates.choosing_fiat_to))
async def fiat_to_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    data = await state.get_data()
    codes = data["to_choices"]
    selected = None
    for code in codes:
        if FIAT_CURRENCIES[code] == message.text:
            selected = code
            break
    if not selected:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(to_currency=selected)
    from_cur = data["from_currency"]
    rate = await get_exchange_rate(from_cur, selected)
    if rate:
        await state.update_data(rate=rate)
        await message.answer(
            get_translation("exchange_rate_prompt", user_id=user_id).format(
                from_currency=FIAT_CURRENCIES[from_cur],
                to_currency=FIAT_CURRENCIES[selected],
                rate=f"{rate:.4f}",
                currency=FIAT_CURRENCIES[from_cur]
            ),
            reply_markup=back_to_currency_kb(user_id)
        )
        await state.set_state(CurrencyStates.fiat_amount)
    else:
        await message.answer(get_translation("error_rate_unavailable", user_id=user_id),
                             reply_markup=back_to_currency_kb(user_id))
        await state.clear()

@currency_router.message(StateFilter(CurrencyStates.fiat_amount))
async def process_fiat_amount(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        amount = float(message.text.replace(",", "."))
        if amount <= 0: raise ValueError
        data = await state.get_data()
        rate = data["rate"]
        from_cur = data["from_currency"]
        to_cur = data["to_currency"]
        result = amount * rate
        text = get_translation("exchange_result", user_id=user_id).format(
            amount=f"{amount:,.2f}",
            from_currency=FIAT_CURRENCIES[from_cur],
            result=f"{result:,.2f}",
            to_currency=FIAT_CURRENCIES[to_cur],
            rate=f"{rate:.4f}"
        )
        await message.answer(text, reply_markup=back_to_currency_kb(user_id))
        await state.clear()
    except ValueError:
        await message.answer(get_translation("error_valid_amount", user_id=user_id),
                             reply_markup=back_to_currency_kb(user_id))

@currency_router.message(lambda msg: msg.text == get_translation("crypto_converter", msg.from_user.id))
async def start_crypto_converter(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    log_event("Валюты и крипта", "Конвертер криптовалют", user_id)
    buttons = [[KeyboardButton(text=cat)] for cat in CRYPTO_CATEGORIES]
    buttons.append([KeyboardButton(text=get_translation("back", user_id)),
                    KeyboardButton(text=get_translation("main_menu", user_id))])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await message.answer(get_translation("choose_crypto_category", user_id=user_id), reply_markup=kb)
    await state.set_state(CurrencyStates.choosing_crypto_category)

@currency_router.message(StateFilter(CurrencyStates.choosing_crypto_category))
async def crypto_category_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    cat = message.text
    if cat not in CRYPTO_CATEGORIES:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    coins = CRYPTO_CATEGORIES[cat]
    buttons = []
    for i in range(0, len(coins), 2):
        row = []
        for c in coins[i:i+2]:
            if c in CRYPTO_CURRENCIES:
                row.append(KeyboardButton(text=CRYPTO_CURRENCIES[c]))
            else:
                logger.warning(f"Монета {c} отсутствует в словаре CRYPTO_CURRENCIES")
        if row:
            buttons.append(row)
    if not buttons:
        await message.answer(get_translation("no_coins_in_category", user_id=user_id))
        return
    buttons.append([KeyboardButton(text=get_translation("back", user_id)),
                    KeyboardButton(text=get_translation("main_menu", user_id))])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await state.update_data(crypto_choices=[c for c in coins if c in CRYPTO_CURRENCIES])
    await message.answer(get_translation("choose_crypto_source", user_id=user_id), reply_markup=kb)
    await state.set_state(CurrencyStates.choosing_crypto_from)

@currency_router.message(StateFilter(CurrencyStates.choosing_crypto_from))
async def crypto_from_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    data = await state.get_data()
    coins = data["crypto_choices"]
    selected = None
    for cid in coins:
        if CRYPTO_CURRENCIES[cid] == message.text:
            selected = cid
            break
    if not selected:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(from_crypto=selected)
    buttons = [[KeyboardButton(text=cat)] for cat in CRYPTO_CATEGORIES]
    buttons.append([KeyboardButton(text=get_translation("back", user_id)),
                    KeyboardButton(text=get_translation("main_menu", user_id))])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await message.answer(get_translation("choose_crypto_target_category", user_id=user_id).format(
        crypto=CRYPTO_CURRENCIES[selected]), reply_markup=kb)
    await state.set_state(CurrencyStates.choosing_crypto_to_category)

@currency_router.message(StateFilter(CurrencyStates.choosing_crypto_to_category))
async def crypto_to_category_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    cat = message.text
    if cat not in CRYPTO_CATEGORIES:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    coins = CRYPTO_CATEGORIES[cat]
    buttons = []
    for i in range(0, len(coins), 2):
        row = []
        for c in coins[i:i+2]:
            if c in CRYPTO_CURRENCIES:
                row.append(KeyboardButton(text=CRYPTO_CURRENCIES[c]))
            else:
                logger.warning(f"Монета {c} отсутствует в словаре CRYPTO_CURRENCIES")
        if row:
            buttons.append(row)
    if not buttons:
        await message.answer(get_translation("no_coins_in_category", user_id=user_id))
        return
    buttons.append([KeyboardButton(text=get_translation("back", user_id)),
                    KeyboardButton(text=get_translation("main_menu", user_id))])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await state.update_data(to_choices=[c for c in coins if c in CRYPTO_CURRENCIES])
    await message.answer(get_translation("choose_crypto_target", user_id=user_id), reply_markup=kb)
    await state.set_state(CurrencyStates.choosing_crypto_to)

@currency_router.message(StateFilter(CurrencyStates.choosing_crypto_to))
async def crypto_to_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    data = await state.get_data()
    coins = data["to_choices"]
    selected = None
    for cid in coins:
        if CRYPTO_CURRENCIES[cid] == message.text:
            selected = cid
            break
    if not selected:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    from_coin = data["from_crypto"]
    price_from = await get_crypto_price(from_coin)
    price_to = await get_crypto_price(selected)
    if price_from and price_to:
        rate = price_from / price_to
        await state.update_data(to_crypto=selected, rate=rate)
        await message.answer(
            get_translation("crypto_rate_prompt", user_id=user_id).format(
                from_coin=CRYPTO_CURRENCIES[from_coin],
                to_coin=CRYPTO_CURRENCIES[selected],
                rate=f"{rate:.6f}",
                currency=CRYPTO_CURRENCIES[from_coin]
            ),
            reply_markup=back_to_currency_kb(user_id)
        )
        await state.set_state(CurrencyStates.crypto_amount)
    else:
        await message.answer(get_translation("error_rate_unavailable", user_id=user_id),
                             reply_markup=back_to_currency_kb(user_id))
        await state.clear()

@currency_router.message(StateFilter(CurrencyStates.crypto_amount))
async def process_crypto_amount(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        amount = float(message.text.replace(",", "."))
        if amount <= 0: raise ValueError
        data = await state.get_data()
        rate = data["rate"]
        from_coin = data["from_crypto"]
        to_coin = data["to_crypto"]
        result = amount * rate
        text = get_translation("crypto_result", user_id=user_id).format(
            amount=f"{amount:,.6f}",
            from_coin=CRYPTO_CURRENCIES[from_coin],
            result=f"{result:,.6f}",
            to_coin=CRYPTO_CURRENCIES[to_coin]
        )
        await message.answer(text, reply_markup=back_to_currency_kb(user_id))
        await state.clear()
    except ValueError:
        await message.answer(get_translation("error_valid_amount", user_id=user_id),
                             reply_markup=back_to_currency_kb(user_id))

@currency_router.message(lambda msg: msg.text == get_translation("top_10", msg.from_user.id))
async def top_10_rates(message: types.Message):
    user_id = message.from_user.id
    log_event("Валюты и крипта", "Текущие курсы (топ-10)", user_id)
    text = await get_top_crypto_prices()
    await message.answer(text, reply_markup=back_to_currency_kb(user_id))

@currency_router.message(lambda msg: msg.text == get_translation("search_crypto", msg.from_user.id))
async def search_crypto_start(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    log_event("Валюты и крипта", "Поиск криптовалюты", user_id)
    await message.answer(get_translation("search_crypto_prompt", user_id=user_id),
                         reply_markup=back_to_currency_kb(user_id))
    await state.set_state(CurrencyStates.waiting_for_crypto_search)

@currency_router.message(StateFilter(CurrencyStates.waiting_for_crypto_search))
async def process_crypto_search(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    query = message.text.strip().lower()
    # Простой поиск по совпадению в названиях валют
    results = []
    for cid, name in CRYPTO_CURRENCIES.items():
        if query in cid.lower() or query in name.lower():
            results.append((cid, name))
    if not results:
        await message.answer(get_translation("search_no_results", user_id=user_id),
                             reply_markup=back_to_currency_kb(user_id))
        await state.clear()
        return
    # Показываем кнопки с найденными вариантами
    buttons = []
    for cid, name in results[:10]:  # ограничим 10 результатами
        buttons.append([KeyboardButton(text=name)])
    buttons.append([KeyboardButton(text=get_translation("back", user_id)),
                    KeyboardButton(text=get_translation("main_menu", user_id))])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await state.update_data(search_results=results)
    await message.answer(get_translation("search_results", user_id=user_id), reply_markup=kb)
    await state.set_state(CurrencyStates.choosing_search_result)

@currency_router.message(StateFilter(CurrencyStates.choosing_search_result))
async def search_result_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    data = await state.get_data()
    results = data["search_results"]
    selected_id = None
    for cid, name in results:
        if name == message.text:
            selected_id = cid
            break
    if not selected_id:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    full_name = CRYPTO_CURRENCIES[selected_id]
    periods = [
        (f"1 {get_translation('day', user_id)}", 1),
        (f"7 {get_translation('days', user_id)}", 7),
        (f"30 {get_translation('days', user_id)}", 30),
        (f"1 {get_translation('year', user_id)}", 365)
    ]
    buttons = []
    for label, days in periods:
        buttons.append([InlineKeyboardButton(text=label, callback_data=f"chart_{selected_id}_{days}")])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer(get_translation("chart_period_prompt", user_id=user_id).format(name=full_name),
                         reply_markup=kb)
    await state.clear()

@currency_router.callback_query(F.data.startswith("chart_"))
async def send_crypto_chart(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    parts = callback.data.split("_")
    days = int(parts[-1])
    coin_id = "_".join(parts[1:-1])
    full_name = CRYPTO_CURRENCIES.get(coin_id, coin_id)
    period_labels = {
        1: f"1 {get_translation('day', user_id)}",
        7: f"7 {get_translation('days', user_id)}",
        30: f"30 {get_translation('days', user_id)}",
        365: f"1 {get_translation('year', user_id)}"
    }
    period_label = period_labels.get(days, "")
    await callback.answer(get_translation("generating_chart", user_id=user_id))
    current_price = await get_crypto_price(coin_id)
    prices = await get_crypto_chart_data(coin_id, days)
    chart_url = generate_chart_url(full_name, prices, period_label)
    if not chart_url:
        await callback.message.edit_text(get_translation("error_chart_failed", user_id=user_id))
        return
    image_bytes = await download_image_bytes(chart_url)
    if not image_bytes:
        await callback.message.edit_text(get_translation("error_chart_failed", user_id=user_id))
        return
    caption = f"📈 <b>{full_name}</b>\n" + (
        get_translation("current_price", user_id=user_id).format(price=f"${current_price:,.2f}")
        if current_price else get_translation("price_unavailable", user_id=user_id)
    )
    await callback.message.answer_photo(
        BufferedInputFile(image_bytes, filename="chart.png"),
        caption=caption
    )
    await callback.message.delete()