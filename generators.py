import io
import logging
import random
import uuid
import string
from aiogram import types, Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.types import BufferedInputFile
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton
from PIL import Image, ImageDraw, ImageFont
import qrcode
from faker import Faker

from db import log_event
from translate import get_translation

logger = logging.getLogger(__name__)

generators_router = Router()

fake = Faker('ru_RU')

try:
    FONT = ImageFont.truetype("arial.ttf", 24)
except:
    FONT = ImageFont.load_default()

class GenStates(StatesGroup):
    waiting_password_length = State()
    waiting_qr_text = State()
    waiting_meme_image = State()
    waiting_meme_top_text = State()
    waiting_meme_bottom_text = State()
    waiting_random_min = State()
    waiting_random_max = State()
    fake_type = State()

# ───────────────── Клавиатуры ─────────────────
def generators_main_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("gen_password", user_id)),
             KeyboardButton(text=get_translation("gen_qr", user_id))],
            [KeyboardButton(text=get_translation("gen_random", user_id)),
             KeyboardButton(text=get_translation("gen_uuid", user_id))],
            [KeyboardButton(text=get_translation("gen_fake", user_id)),
             KeyboardButton(text=get_translation("gen_meme", user_id))],
            [KeyboardButton(text=get_translation("main_menu", user_id))]
        ],
        resize_keyboard=True
    )

def back_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Назад (Генер.)"), KeyboardButton(text="🏠 Главное меню")]],
        resize_keyboard=True
    )

# ───────────────── Вход в модуль ─────────────────
@generators_router.message(lambda msg: msg.text == get_translation("generators", msg.from_user.id))
async def enter_generators(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("generators_menu", user_id=user_id),
                         reply_markup=generators_main_kb(user_id))

# ───────────────── Навигация ─────────────────
@generators_router.message(F.text == "🔙 Назад (Генер.)")
async def back_to_generators_menu(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("generators_menu", user_id=user_id),
                         reply_markup=generators_main_kb(user_id))

@generators_router.message(F.text == "🏠 Главное меню")
async def go_main(message: types.Message, state: FSMContext):
    await state.clear()
    from main import get_main_kb
    user_id = message.from_user.id
    await message.answer(get_translation("main_menu", user_id=user_id),
                         reply_markup=get_main_kb(user_id))

# ───────────────── Генератор паролей ─────────────────
@generators_router.message(lambda msg: msg.text == get_translation("gen_password", msg.from_user.id))
async def start_password(message: types.Message, state: FSMContext):
    log_event("Генераторы", "Генератор паролей", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("password_length_prompt", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(GenStates.waiting_password_length)

@generators_router.message(StateFilter(GenStates.waiting_password_length), ~F.text.in_(["🔙 Назад (Генер.)", "🏠 Главное меню"]))
async def generate_password(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        length = int(message.text)
        if length < 4 or length > 128:
            raise ValueError
    except ValueError:
        await message.answer(get_translation("error_positive_number", user_id=user_id))
        return

    chars = string.ascii_letters + string.digits + "!@#$%^&*()-_=+[]{}|;:',.<>?/"
    password = ''.join(random.choices(chars, k=length))
    await message.answer(get_translation("password_generated", user_id=user_id).format(password=password),
                         reply_markup=back_kb())
    await state.clear()

# ───────────────── QR-код ─────────────────
@generators_router.message(lambda msg: msg.text == get_translation("gen_qr", msg.from_user.id))
async def start_qr(message: types.Message, state: FSMContext):
    log_event("Генераторы", "QR-код", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("qr_prompt", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(GenStates.waiting_qr_text)

@generators_router.message(StateFilter(GenStates.waiting_qr_text), ~F.text.in_(["🔙 Назад (Генер.)", "🏠 Главное меню"]))
async def generate_qr(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text = message.text.strip()
    if not text:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return

    img = qrcode.make(text)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    await message.answer_photo(
        BufferedInputFile(buf.getvalue(), filename="qr.png"),
        caption=get_translation("qr_generated", user_id=user_id).format(text=text)
    )
    await message.answer(get_translation("meme_ready", user_id=user_id), reply_markup=back_kb())
    await state.clear()

# ───────────────── Случайности ─────────────────
@generators_router.message(lambda msg: msg.text == get_translation("gen_random", msg.from_user.id))
async def start_random_menu(message: types.Message, state: FSMContext):
    log_event("Генераторы", "Случайности", message.from_user.id)
    user_id = message.from_user.id
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("dice", user_id)),
             KeyboardButton(text=get_translation("coin", user_id))],
            [KeyboardButton(text=get_translation("random_range", user_id))],
            [KeyboardButton(text="🔙 Назад (Генер.)"), KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )
    await message.answer(get_translation("random_menu", user_id=user_id), reply_markup=kb)

@generators_router.message(lambda msg: msg.text == get_translation("dice", msg.from_user.id))
async def random_dice(message: types.Message):
    log_event("Генераторы", "Случайности: Кубик", message.from_user.id)
    result = random.randint(1, 6)
    await message.answer(get_translation("dice_result", user_id=message.from_user.id).format(result=result))

@generators_router.message(lambda msg: msg.text == get_translation("coin", msg.from_user.id))
async def random_coin(message: types.Message):
    log_event("Генераторы", "Случайности: Монетка", message.from_user.id)
    result = random.choice(["Орёл", "Решка"])
    await message.answer(get_translation("coin_result", user_id=message.from_user.id).format(result=result))

@generators_router.message(lambda msg: msg.text == get_translation("random_range", msg.from_user.id))
async def random_range_start(message: types.Message, state: FSMContext):
    log_event("Генераторы", "Случайности: Диапазон", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("random_min_prompt", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(GenStates.waiting_random_min)

@generators_router.message(StateFilter(GenStates.waiting_random_min), ~F.text.in_(["🔙 Назад (Генер.)", "🏠 Главное меню"]))
async def random_min(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        mn = float(message.text.replace(",", "."))
        await state.update_data(r_min=mn)
        await message.answer(get_translation("random_max_prompt", user_id=user_id),
                             reply_markup=back_kb())
        await state.set_state(GenStates.waiting_random_max)
    except ValueError:
        await message.answer(get_translation("error_positive_number", user_id=user_id))

@generators_router.message(StateFilter(GenStates.waiting_random_max), ~F.text.in_(["🔙 Назад (Генер.)", "🏠 Главное меню"]))
async def random_max(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        mx = float(message.text.replace(",", "."))
        data = await state.get_data()
        mn = data['r_min']
        if mn >= mx:
            await message.answer(get_translation("error_choose_option", user_id=user_id))
            return
        if isinstance(mn, int) and isinstance(mx, int):
            result = random.randint(int(mn), int(mx))
        else:
            result = round(random.uniform(mn, mx), 4)
        await message.answer(get_translation("random_result", user_id=user_id).format(result=result),
                             reply_markup=back_kb())
        await state.clear()
    except ValueError:
        await message.answer(get_translation("error_positive_number", user_id=user_id))

# ───────────────── UUID ─────────────────
@generators_router.message(lambda msg: msg.text == get_translation("gen_uuid", msg.from_user.id))
async def generate_uuid(message: types.Message):
    log_event("Генераторы", "UUID", message.from_user.id)
    new_uuid = str(uuid.uuid4())
    await message.answer(get_translation("uuid_result", user_id=message.from_user.id).format(uuid=new_uuid))

# ───────────────── Фейковые данные ─────────────────
@generators_router.message(lambda msg: msg.text == get_translation("gen_fake", msg.from_user.id))
async def start_fake(message: types.Message, state: FSMContext):
    log_event("Генераторы", "Фейковые данные", message.from_user.id)
    user_id = message.from_user.id
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("fake_name", user_id)),
             KeyboardButton(text=get_translation("fake_email", user_id))],
            [KeyboardButton(text=get_translation("fake_phone", user_id)),
             KeyboardButton(text=get_translation("fake_address", user_id))],
            [KeyboardButton(text=get_translation("fake_company", user_id)),
             KeyboardButton(text=get_translation("fake_text", user_id))],
            [KeyboardButton(text="🔙 Назад (Генер.)"), KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )
    await message.answer(get_translation("fake_menu", user_id=user_id), reply_markup=kb)
    await state.set_state(GenStates.fake_type)

@generators_router.message(StateFilter(GenStates.fake_type), ~F.text.in_(["🔙 Назад (Генер.)", "🏠 Главное меню"]))
async def generate_fake(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    ftype = message.text
    fake_data = ""
    if ftype == get_translation("fake_name", user_id):
        fake_data = fake.name()
    elif ftype == get_translation("fake_email", user_id):
        fake_data = fake.email()
    elif ftype == get_translation("fake_phone", user_id):
        fake_data = fake.phone_number()
    elif ftype == get_translation("fake_address", user_id):
        fake_data = fake.address()
    elif ftype == get_translation("fake_company", user_id):
        fake_data = fake.company()
    elif ftype == get_translation("fake_text", user_id):
        fake_data = fake.text(max_nb_chars=200)
    else:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    log_event("Генераторы", f"Фейковые данные: {ftype}", user_id)
    await message.answer(get_translation("fake_generated", user_id=user_id).format(data=fake_data),
                         reply_markup=back_kb())
    await state.clear()

# ───────────────── Мем ─────────────────
@generators_router.message(lambda msg: msg.text == get_translation("gen_meme", msg.from_user.id))
async def start_meme(message: types.Message, state: FSMContext):
    log_event("Генераторы", "Мемы", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("meme_image_prompt", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(GenStates.waiting_meme_image)

# === ИСПРАВЛЕНО: обёрнуто в StateFilter ===
@generators_router.message(StateFilter(GenStates.waiting_meme_image), F.photo | F.document)
async def meme_image(message: types.Message, state: FSMContext):
    if message.photo:
        file_id = message.photo[-1].file_id
    elif message.document:
        file_id = message.document.file_id
    else:
        await message.answer("❌ Отправьте изображение.")
        return

    file = await message.bot.get_file(file_id)
    file_bytes = await message.bot.download_file(file.file_path)
    await state.update_data(meme_image=file_bytes.getvalue())
    await message.answer(get_translation("meme_top_text", user_id=message.from_user.id),
                         reply_markup=back_kb())
    await state.set_state(GenStates.waiting_meme_top_text)

@generators_router.message(StateFilter(GenStates.waiting_meme_top_text), ~F.text.in_(["🔙 Назад (Генер.)", "🏠 Главное меню"]))
async def meme_top_text(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    top_text = message.text.strip()
    if top_text == "-":
        top_text = ""
    await state.update_data(meme_top=top_text)
    await message.answer(get_translation("meme_bottom_text", user_id=user_id),
                         reply_markup=back_kb())
    await state.set_state(GenStates.waiting_meme_bottom_text)

@generators_router.message(StateFilter(GenStates.waiting_meme_bottom_text), ~F.text.in_(["🔙 Назад (Генер.)", "🏠 Главное меню"]))
async def meme_bottom_text(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    bottom_text = message.text.strip()
    if bottom_text == "-":
        bottom_text = ""
    data = await state.get_data()
    image_bytes = data['meme_image']
    top_text = data['meme_top']

    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    draw = ImageDraw.Draw(image)
    width, height = image.size

    font_large = FONT

    if top_text:
        bbox = draw.textbbox((0,0), top_text, font=font_large)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        x = (width - tw) / 2
        y = 10
        draw.text((x-1, y), top_text, font=font_large, fill="black")
        draw.text((x+1, y), top_text, font=font_large, fill="black")
        draw.text((x, y-1), top_text, font=font_large, fill="black")
        draw.text((x, y+1), top_text, font=font_large, fill="black")
        draw.text((x, y), top_text, font=font_large, fill="white")

    if bottom_text:
        bbox = draw.textbbox((0,0), bottom_text, font=font_large)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        x = (width - tw) / 2
        y = height - th - 20
        draw.text((x-1, y), bottom_text, font=font_large, fill="black")
        draw.text((x+1, y), bottom_text, font=font_large, fill="black")
        draw.text((x, y-1), bottom_text, font=font_large, fill="black")
        draw.text((x, y+1), bottom_text, font=font_large, fill="black")
        draw.text((x, y), bottom_text, font=font_large, fill="white")

    buf = io.BytesIO()
    image.save(buf, format="JPEG")
    buf.seek(0)

    await message.answer_photo(
        BufferedInputFile(buf.getvalue(), filename="meme.jpg"),
        caption=get_translation("meme_ready", user_id=user_id)
    )
    await message.answer(get_translation("meme_ready", user_id=user_id), reply_markup=back_kb())
    await state.clear()