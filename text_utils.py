import hashlib
import base64
import logging
from urllib.parse import quote, unquote

from aiogram import types, Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton

from db import log_event
from translate import get_translation

logger = logging.getLogger(__name__)

text_router = Router()

class TextStates(StatesGroup):
    waiting_for_translit_text = State()
    waiting_for_count_text = State()
    waiting_for_case_text = State()
    waiting_for_replace_original = State()
    waiting_for_replace_old = State()
    waiting_for_replace_new = State()
    waiting_for_sort_lines = State()
    waiting_for_sort_order = State()
    waiting_for_duplicate_lines = State()
    waiting_for_hash_algorithm = State()
    waiting_for_hash_text = State()
    waiting_for_base64_action = State()
    waiting_for_base64_text = State()

# ───────────────── Клавиатуры ─────────────────
def text_main_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("translit", user_id)),
             KeyboardButton(text=get_translation("count", user_id))],
            [KeyboardButton(text=get_translation("case", user_id)),
             KeyboardButton(text=get_translation("replace", user_id))],
            [KeyboardButton(text=get_translation("sort", user_id)),
             KeyboardButton(text=get_translation("duplicate", user_id))],
            [KeyboardButton(text=get_translation("hash", user_id)),
             KeyboardButton(text=get_translation("base64", user_id))],
            [KeyboardButton(text=get_translation("main_menu", user_id))]
        ],
        resize_keyboard=True
    )

def back_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Назад (Текст)"), KeyboardButton(text="🏠 Главное меню")]],
        resize_keyboard=True
    )

# ───────────────── Вход в модуль ─────────────────
@text_router.message(lambda msg: msg.text == get_translation("text", msg.from_user.id))
async def enter_text(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("text_utils_menu", user_id=user_id),
                         reply_markup=text_main_kb(user_id))

# ───────────────── Навигация ─────────────────
@text_router.message(F.text == "🔙 Назад (Текст)")
async def back_to_text_menu(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("text_utils_menu", user_id=user_id),
                         reply_markup=text_main_kb(user_id))

@text_router.message(F.text == "🏠 Главное меню")
async def go_main(message: types.Message, state: FSMContext):
    await state.clear()
    from main import get_main_kb
    user_id = message.from_user.id
    await message.answer(get_translation("main_menu", user_id=user_id),
                         reply_markup=get_main_kb(user_id))

# ==================== ТРАНСЛИТЕРАЦИЯ ====================
@text_router.message(lambda msg: msg.text == get_translation("translit", msg.from_user.id))
async def start_translit(message: types.Message, state: FSMContext):
    log_event("Текст", "Транслитерация", message.from_user.id)
    user_id = message.from_user.id
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("ru_en", user_id)),
             KeyboardButton(text=get_translation("en_ru", user_id))],
            [KeyboardButton(text="🔙 Назад (Текст)"), KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )
    await message.answer(get_translation("translit_direction", user_id=user_id), reply_markup=kb)
    await state.set_state(TextStates.waiting_for_translit_text)

@text_router.message(StateFilter(TextStates.waiting_for_translit_text), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def do_translit(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text = message.text.strip()
    if not text:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    data = await state.get_data()
    direction = data.get("translit_direction", "ru_en")
    ru_to_lat = {
        'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'yo',
        'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm',
        'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
        'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'sch',
        'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
        'А': 'A', 'Б': 'B', 'В': 'V', 'Г': 'G', 'Д': 'D', 'Е': 'E', 'Ё': 'Yo',
        'Ж': 'Zh', 'З': 'Z', 'И': 'I', 'Й': 'Y', 'К': 'K', 'Л': 'L', 'М': 'M',
        'Н': 'N', 'О': 'O', 'П': 'P', 'Р': 'R', 'С': 'S', 'Т': 'T', 'У': 'U',
        'Ф': 'F', 'Х': 'Kh', 'Ц': 'Ts', 'Ч': 'Ch', 'Ш': 'Sh', 'Щ': 'Sch',
        'Ъ': '', 'Ы': 'Y', 'Ь': '', 'Э': 'E', 'Ю': 'Yu', 'Я': 'Ya'
    }
    lat_to_ru = {v: k for k, v in ru_to_lat.items() if v}
    try:
        if direction == "ru_en":
            result = ''.join(ru_to_lat.get(ch, ch) for ch in text)
        else:
            result = text
            for lat, ru in lat_to_ru.items():
                result = result.replace(lat, ru)
        await message.answer(get_translation("translit_result", user_id=user_id).format(result=result),
                             reply_markup=back_kb())
        await state.clear()
    except Exception as e:
        logger.error(f"Translit error: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
        await state.clear()

# ==================== ПОДСЧЁТ ====================
@text_router.message(lambda msg: msg.text == get_translation("count", msg.from_user.id))
async def start_count(message: types.Message, state: FSMContext):
    log_event("Текст", "Подсчёт символов/слов", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("count_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(TextStates.waiting_for_count_text)

@text_router.message(StateFilter(TextStates.waiting_for_count_text), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def count_chars_words(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text = message.text.strip()
    if not text:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    chars = len(text)
    chars_no_space = len(text.replace(" ", ""))
    words = len(text.split())
    await message.answer(
        f"🔤 <b>{get_translation('statistics', user_id)}:</b>\n"
        f"• {get_translation('chars_with_spaces', user_id)}: {chars}\n"
        f"• {get_translation('chars_without_spaces', user_id)}: {chars_no_space}\n"
        f"• {get_translation('words', user_id)}: {words}",
        reply_markup=back_kb()
    )
    await state.clear()

# ==================== РЕГИСТРЫ ====================
@text_router.message(lambda msg: msg.text == get_translation("case", msg.from_user.id))
async def start_case(message: types.Message, state: FSMContext):
    log_event("Текст", "Регистры", message.from_user.id)
    user_id = message.from_user.id
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("case_upper", user_id)),
             KeyboardButton(text=get_translation("case_lower", user_id))],
            [KeyboardButton(text=get_translation("case_title", user_id)),
             KeyboardButton(text=get_translation("case_invert", user_id))],
            [KeyboardButton(text="🔙 Назад (Текст)"), KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )
    await message.answer(get_translation("case_prompt", user_id=user_id), reply_markup=kb)
    await state.set_state(TextStates.waiting_for_case_text)

@text_router.message(StateFilter(TextStates.waiting_for_case_text), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def apply_case(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text = message.text.strip()
    if not text:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    action = message.text
    if action == get_translation("case_upper", user_id):
        result = text.upper()
    elif action == get_translation("case_lower", user_id):
        result = text.lower()
    elif action == get_translation("case_title", user_id):
        result = text.title()
    elif action == get_translation("case_invert", user_id):
        result = text.swapcase()
    else:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await message.answer(f"🔠 {get_translation('result', user_id)}:\n<code>{result}</code>",
                         reply_markup=back_kb())
    await state.clear()

# ==================== ПОИСК И ЗАМЕНА ====================
@text_router.message(lambda msg: msg.text == get_translation("replace", msg.from_user.id))
async def start_replace(message: types.Message, state: FSMContext):
    log_event("Текст", "Поиск и замена", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("replace_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(TextStates.waiting_for_replace_original)

@text_router.message(StateFilter(TextStates.waiting_for_replace_original), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def replace_original(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await state.update_data(replace_text=message.text)
    await message.answer(get_translation("search_for", user_id=user_id), reply_markup=back_kb())
    await state.set_state(TextStates.waiting_for_replace_old)

@text_router.message(StateFilter(TextStates.waiting_for_replace_old), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def replace_old(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    await state.update_data(replace_old=message.text)
    await message.answer(get_translation("replace_with", user_id=user_id), reply_markup=back_kb())
    await state.set_state(TextStates.waiting_for_replace_new)

@text_router.message(StateFilter(TextStates.waiting_for_replace_new), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def replace_new(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    data = await state.get_data()
    text = data["replace_text"]
    old = data["replace_old"]
    new = message.text
    result = text.replace(old, new)
    await message.answer(get_translation("replace_result", user_id=user_id).format(result=result),
                         reply_markup=back_kb())
    await state.clear()

# ==================== СОРТИРОВКА СТРОК ====================
@text_router.message(lambda msg: msg.text == get_translation("sort", msg.from_user.id))
async def start_sort(message: types.Message, state: FSMContext):
    log_event("Текст", "Сортировка строк", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("sort_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(TextStates.waiting_for_sort_lines)

@text_router.message(StateFilter(TextStates.waiting_for_sort_lines), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def sort_lines_input(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lines = message.text.strip().split('\n')
    if len(lines) < 2:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(sort_lines=lines)
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("sort_asc", user_id)),
             KeyboardButton(text=get_translation("sort_desc", user_id))],
            [KeyboardButton(text="🔙 Назад (Текст)"), KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )
    await message.answer(get_translation("sort_order", user_id=user_id), reply_markup=kb)
    await state.set_state(TextStates.waiting_for_sort_order)

@text_router.message(StateFilter(TextStates.waiting_for_sort_order), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def sort_lines_execute(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    order = message.text
    data = await state.get_data()
    lines = data["sort_lines"]
    if order == get_translation("sort_asc", user_id):
        sorted_lines = sorted(lines)
    else:
        sorted_lines = sorted(lines, reverse=True)
    result = "\n".join(sorted_lines)
    await message.answer(get_translation("sort_result", user_id=user_id).format(result=result),
                         reply_markup=back_kb())
    await state.clear()

# ==================== УДАЛЕНИЕ ДУБЛИКАТОВ ====================
@text_router.message(lambda msg: msg.text == get_translation("duplicate", msg.from_user.id))
async def start_duplicate(message: types.Message, state: FSMContext):
    log_event("Текст", "Удаление дубликатов", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("duplicate_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(TextStates.waiting_for_duplicate_lines)

@text_router.message(StateFilter(TextStates.waiting_for_duplicate_lines), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def remove_duplicates(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lines = message.text.strip().split('\n')
    unique = list(dict.fromkeys(lines))
    result = "\n".join(unique)
    await message.answer(get_translation("duplicate_result", user_id=user_id).format(result=result),
                         reply_markup=back_kb())
    await state.clear()

# ==================== ХЕШИРОВАНИЕ ====================
@text_router.message(lambda msg: msg.text == get_translation("hash", msg.from_user.id))
async def start_hash(message: types.Message, state: FSMContext):
    log_event("Текст", "Хеширование", message.from_user.id)
    user_id = message.from_user.id
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="MD5"), KeyboardButton(text="SHA1")],
            [KeyboardButton(text="SHA256")],
            [KeyboardButton(text="🔙 Назад (Текст)"), KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )
    await message.answer(get_translation("hash_prompt", user_id=user_id), reply_markup=kb)
    await state.set_state(TextStates.waiting_for_hash_algorithm)

@text_router.message(StateFilter(TextStates.waiting_for_hash_algorithm), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def hash_algorithm_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    algo = message.text.upper()
    if algo not in ("MD5", "SHA1", "SHA256"):
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(hash_algo=algo)
    await message.answer(get_translation("hash_input", user_id=user_id), reply_markup=back_kb())
    await state.set_state(TextStates.waiting_for_hash_text)

@text_router.message(StateFilter(TextStates.waiting_for_hash_text), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def compute_hash(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text = message.text.strip()
    if not text:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    data = await state.get_data()
    algo = data["hash_algo"]
    if algo == "MD5":
        h = hashlib.md5(text.encode()).hexdigest()
    elif algo == "SHA1":
        h = hashlib.sha1(text.encode()).hexdigest()
    else:
        h = hashlib.sha256(text.encode()).hexdigest()
    await message.answer(get_translation("hash_result", user_id=user_id).format(algo=algo, hash=h),
                         reply_markup=back_kb())
    await state.clear()

# ==================== BASE64 ====================
@text_router.message(lambda msg: msg.text == get_translation("base64", msg.from_user.id))
async def start_base64(message: types.Message, state: FSMContext):
    log_event("Текст", "Base64", message.from_user.id)
    user_id = message.from_user.id
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("base64_encode", user_id)),
             KeyboardButton(text=get_translation("base64_decode", user_id))],
            [KeyboardButton(text="🔙 Назад (Текст)"), KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )
    await message.answer(get_translation("base64_action", user_id=user_id), reply_markup=kb)
    await state.set_state(TextStates.waiting_for_base64_action)

@text_router.message(StateFilter(TextStates.waiting_for_base64_action), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def base64_action_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    action = message.text
    if action not in (get_translation("base64_encode", user_id), get_translation("base64_decode", user_id)):
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(base64_action=action)
    await message.answer(get_translation("enter_text", user_id=user_id), reply_markup=back_kb())
    await state.set_state(TextStates.waiting_for_base64_text)

@text_router.message(StateFilter(TextStates.waiting_for_base64_text), ~F.text.in_(["🔙 Назад (Текст)", "🏠 Главное меню"]))
async def process_base64(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text = message.text.strip()
    if not text:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    data = await state.get_data()
    action = data["base64_action"]
    try:
        if action == get_translation("base64_encode", user_id):
            result = base64.b64encode(text.encode()).decode()
        else:
            result = base64.b64decode(text).decode()
        await message.answer(get_translation("base64_result", user_id=user_id).format(result=result),
                             reply_markup=back_kb())
    except Exception as e:
        logger.error(f"Base64 error: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    await state.clear()