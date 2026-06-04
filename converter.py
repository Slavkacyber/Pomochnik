import os
import io
import csv
import json as json_module
import logging
import zipfile
import tempfile
import shutil

from aiogram import types, Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.types import BufferedInputFile, FSInputFile
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton

from PIL import Image
import PyPDF2
import rarfile
import py7zr
import openpyxl

from db import log_event
from translate import get_translation

logger = logging.getLogger(__name__)

converter_router = Router()

TEMP_DIR = "temp_converter"
os.makedirs(TEMP_DIR, exist_ok=True)

class ConverterStates(StatesGroup):
    choosing_image_format = State()
    waiting_image_file = State()
    choosing_doc_action = State()
    waiting_doc_file = State()
    choosing_table_action = State()
    waiting_table_file = State()
    waiting_archive_file = State()

# ───────────────── Клавиатуры ─────────────────
def converter_main_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("conv_image", user_id)),
             KeyboardButton(text=get_translation("conv_docs", user_id))],
            [KeyboardButton(text=get_translation("conv_tables", user_id)),
             KeyboardButton(text=get_translation("conv_archives", user_id))],
            [KeyboardButton(text=get_translation("main_menu", user_id))]
        ],
        resize_keyboard=True
    )

def back_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Назад (Файлы)"), KeyboardButton(text="🏠 Главное меню")]],
        resize_keyboard=True
    )

def image_format_kb(user_id: int):
    formats = ["PNG", "JPG", "BMP", "GIF", "WEBP", "ICO", "TIFF"]
    buttons = []
    for i in range(0, len(formats), 2):
        row = [KeyboardButton(text=f) for f in formats[i:i+2]]
        buttons.append(row)
    buttons.append([KeyboardButton(text="🔙 Назад (Файлы)"), KeyboardButton(text="🏠 Главное меню")])
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def doc_action_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("docx_to_pdf", user_id)),
             KeyboardButton(text=get_translation("pdf_to_txt", user_id))],
            [KeyboardButton(text="🔙 Назад (Файлы)"), KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )

def table_action_kb(user_id: int):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("xlsx_to_csv", user_id)),
             KeyboardButton(text=get_translation("csv_to_json", user_id))],
            [KeyboardButton(text=get_translation("json_to_csv", user_id))],
            [KeyboardButton(text="🔙 Назад (Файлы)"), KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )

# ───────────────── Вход в модуль ─────────────────
@converter_router.message(lambda msg: msg.text == get_translation("files", msg.from_user.id))
async def enter_converter(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("converter_menu", user_id=user_id),
                         reply_markup=converter_main_kb(user_id))

# ───────────────── Навигация ─────────────────
@converter_router.message(F.text == "🔙 Назад (Файлы)")
async def back_to_converter_menu(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("converter_menu", user_id=user_id),
                         reply_markup=converter_main_kb(user_id))

@converter_router.message(F.text == "🏠 Главное меню")
async def go_main(message: types.Message, state: FSMContext):
    await state.clear()
    from main import get_main_kb
    user_id = message.from_user.id
    await message.answer(get_translation("main_menu", user_id=user_id),
                         reply_markup=get_main_kb(user_id))

# ==================== ИЗОБРАЖЕНИЯ ====================
@converter_router.message(lambda msg: msg.text == get_translation("conv_image", msg.from_user.id))
async def start_image_conversion(message: types.Message, state: FSMContext):
    log_event("Конвертация файлов", "Изображения", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("choose_format", user_id=user_id),
                         reply_markup=image_format_kb(user_id))
    await state.set_state(ConverterStates.choosing_image_format)

@converter_router.message(StateFilter(ConverterStates.choosing_image_format), ~F.text.in_(["🔙 Назад (Файлы)", "🏠 Главное меню"]))
async def image_format_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    target_format = message.text.upper()
    valid_formats = ["PNG", "JPG", "BMP", "GIF", "WEBP", "ICO", "TIFF"]
    if target_format not in valid_formats:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(target_format=target_format)
    await message.answer(get_translation("send_image", user_id=user_id), reply_markup=back_kb())
    await state.set_state(ConverterStates.waiting_image_file)

# === ИСПРАВЛЕНО: добавлен StateFilter ===
@converter_router.message(StateFilter(ConverterStates.waiting_image_file), F.photo | F.document)
async def receive_image_file(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if message.photo:
        file_id = message.photo[-1].file_id
        file_name = "image.jpg"
    elif message.document:
        file_id = message.document.file_id
        file_name = message.document.file_name or "file"
    else:
        await message.answer("❌ Отправьте изображение.")
        return

    data = await state.get_data()
    target_format = data["target_format"]

    file = await message.bot.get_file(file_id)
    file_bytes = await message.bot.download_file(file.file_path)

    try:
        image = Image.open(io.BytesIO(file_bytes.getvalue()))
        if target_format in ("JPG", "JPEG") and image.mode in ("RGBA", "P"):
            image = image.convert("RGB")

        output = io.BytesIO()
        image.save(output, format=target_format)
        output.seek(0)

        base_name = os.path.splitext(file_name)[0]
        new_filename = f"{base_name}.{target_format.lower()}"

        await message.answer_document(
            BufferedInputFile(output.getvalue(), filename=new_filename),
            caption=get_translation("image_converted", user_id=user_id).format(format=target_format)
        )
        await message.answer(get_translation("meme_ready", user_id=user_id), reply_markup=back_kb())
        await state.clear()
    except Exception as e:
        logger.error(f"Ошибка конвертации изображения: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
        await state.clear()

# ==================== ДОКУМЕНТЫ ====================
@converter_router.message(lambda msg: msg.text == get_translation("conv_docs", msg.from_user.id))
async def start_doc_conversion(message: types.Message, state: FSMContext):
    log_event("Конвертация файлов", "Документы", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("doc_actions", user_id=user_id),
                         reply_markup=doc_action_kb(user_id))
    await state.set_state(ConverterStates.choosing_doc_action)

@converter_router.message(StateFilter(ConverterStates.choosing_doc_action), ~F.text.in_(["🔙 Назад (Файлы)", "🏠 Главное меню"]))
async def doc_action_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    action = message.text
    if action not in (get_translation("docx_to_pdf", user_id), get_translation("pdf_to_txt", user_id)):
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(doc_action=action)
    hint = "DOCX" if "DOCX" in action else "PDF"
    await message.answer(get_translation("send_doc", user_id=user_id) + f" ({hint})", reply_markup=back_kb())
    await state.set_state(ConverterStates.waiting_doc_file)

# === ИСПРАВЛЕНО: добавлен StateFilter ===
@converter_router.message(StateFilter(ConverterStates.waiting_doc_file), F.document)
async def receive_doc_file(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    file_id = message.document.file_id
    file_name = message.document.file_name
    data = await state.get_data()
    action = data.get("doc_action")

    if not file_name:
        await message.answer("❌ Невозможно определить тип файла.")
        return

    file = await message.bot.get_file(file_id)
    file_bytes = await message.bot.download_file(file.file_path)

    input_path = os.path.join(TEMP_DIR, file_name)
    with open(input_path, "wb") as f:
        f.write(file_bytes.getvalue())

    try:
        if action == get_translation("docx_to_pdf", user_id):
            if not file_name.lower().endswith(".docx"):
                await message.answer("❌ Пришлите DOCX файл.")
                return
            import subprocess
            result = subprocess.run(
                ["libreoffice", "--headless", "--convert-to", "pdf", "--outdir", TEMP_DIR, input_path],
                capture_output=True, text=True
            )
            if result.returncode != 0:
                raise Exception("LibreOffice не смог конвертировать файл. Установите LibreOffice.")
            pdf_name = os.path.splitext(file_name)[0] + ".pdf"
            output_path = os.path.join(TEMP_DIR, pdf_name)
            if os.path.exists(output_path):
                doc = FSInputFile(output_path)
                await message.answer_document(doc, caption=get_translation("docx_to_pdf", user_id))
                os.remove(output_path)
            else:
                await message.answer("❌ Не удалось найти сконвертированный файл.")

        elif action == get_translation("pdf_to_txt", user_id):
            if not file_name.lower().endswith(".pdf"):
                await message.answer("❌ Пришлите PDF файл.")
                return
            reader = PyPDF2.PdfReader(io.BytesIO(file_bytes.getvalue()))
            text = ""
            for page in reader.pages:
                text += page.extract_text() + "\n"
            txt_file = BufferedInputFile(text.encode("utf-8"), filename=os.path.splitext(file_name)[0] + ".txt")
            await message.answer_document(txt_file, caption=get_translation("pdf_to_txt", user_id))

        await message.answer(get_translation("meme_ready", user_id=user_id), reply_markup=back_kb())
    except Exception as e:
        logger.error(f"Ошибка конвертации документа: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    finally:
        if os.path.exists(input_path):
            os.remove(input_path)
        await state.clear()

# ==================== ТАБЛИЦЫ ====================
@converter_router.message(lambda msg: msg.text == get_translation("conv_tables", msg.from_user.id))
async def start_table_conversion(message: types.Message, state: FSMContext):
    log_event("Конвертация файлов", "Таблицы", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("table_actions", user_id=user_id),
                         reply_markup=table_action_kb(user_id))
    await state.set_state(ConverterStates.choosing_table_action)

@converter_router.message(StateFilter(ConverterStates.choosing_table_action), ~F.text.in_(["🔙 Назад (Файлы)", "🏠 Главное меню"]))
async def table_action_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    action = message.text
    valid_actions = [
        get_translation("xlsx_to_csv", user_id),
        get_translation("csv_to_json", user_id),
        get_translation("json_to_csv", user_id)
    ]
    if action not in valid_actions:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(table_action=action)
    ext_hint = {
        get_translation("xlsx_to_csv", user_id): ".xlsx",
        get_translation("csv_to_json", user_id): ".csv",
        get_translation("json_to_csv", user_id): ".json"
    }[action]
    await message.answer(get_translation("send_doc", user_id=user_id) + f" ({ext_hint})", reply_markup=back_kb())
    await state.set_state(ConverterStates.waiting_table_file)

# === ИСПРАВЛЕНО: добавлен StateFilter ===
@converter_router.message(StateFilter(ConverterStates.waiting_table_file), F.document)
async def receive_table_file(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    file_id = message.document.file_id
    file_name = message.document.file_name
    data = await state.get_data()
    action = data.get("table_action")

    file = await message.bot.get_file(file_id)
    file_bytes = await message.bot.download_file(file.file_path)

    try:
        if action == get_translation("xlsx_to_csv", user_id):
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes.getvalue()))
            sheet = wb.active
            output = io.StringIO()
            writer = csv.writer(output)
            for row in sheet.iter_rows(values_only=True):
                writer.writerow(row)
            csv_data = output.getvalue().encode("utf-8")
            await message.answer_document(
                BufferedInputFile(csv_data, filename=os.path.splitext(file_name)[0] + ".csv"),
                caption=get_translation("xlsx_to_csv", user_id)
            )
        elif action == get_translation("csv_to_json", user_id):
            csv_content = file_bytes.getvalue().decode("utf-8")
            reader = csv.DictReader(io.StringIO(csv_content))
            rows = list(reader)
            json_data = json_module.dumps(rows, indent=2, ensure_ascii=False).encode("utf-8")
            await message.answer_document(
                BufferedInputFile(json_data, filename=os.path.splitext(file_name)[0] + ".json"),
                caption=get_translation("csv_to_json", user_id)
            )
        elif action == get_translation("json_to_csv", user_id):
            json_content = json_module.loads(file_bytes.getvalue().decode("utf-8"))
            if not isinstance(json_content, list):
                json_content = [json_content]
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=json_content[0].keys())
            writer.writeheader()
            writer.writerows(json_content)
            csv_data = output.getvalue().encode("utf-8")
            await message.answer_document(
                BufferedInputFile(csv_data, filename=os.path.splitext(file_name)[0] + ".csv"),
                caption=get_translation("json_to_csv", user_id)
            )
        await message.answer(get_translation("meme_ready", user_id=user_id), reply_markup=back_kb())
    except Exception as e:
        logger.error(f"Ошибка конвертации таблицы: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    finally:
        await state.clear()

# ==================== АРХИВЫ ====================
@converter_router.message(lambda msg: msg.text == get_translation("conv_archives", msg.from_user.id))
async def start_archive_conversion(message: types.Message, state: FSMContext):
    log_event("Конвертация файлов", "Архивы", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("archive_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(ConverterStates.waiting_archive_file)

# === ИСПРАВЛЕНО: добавлен StateFilter ===
@converter_router.message(StateFilter(ConverterStates.waiting_archive_file), F.document)
async def handle_archive(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    file_id = message.document.file_id
    file_name = message.document.file_name or "archive"
    file = await message.bot.get_file(file_id)
    file_bytes = await message.bot.download_file(file.file_path)

    ext = os.path.splitext(file_name)[1].lower()
    temp_dir = tempfile.mkdtemp(dir=TEMP_DIR)
    try:
        if ext == ".zip":
            with zipfile.ZipFile(io.BytesIO(file_bytes.getvalue())) as zf:
                zf.extractall(temp_dir)
        elif ext in (".rar", ".cbr"):
            with rarfile.RarFile(io.BytesIO(file_bytes.getvalue())) as rf:
                rf.extractall(temp_dir)
        elif ext == ".7z":
            with py7zr.SevenZipFile(io.BytesIO(file_bytes.getvalue()), mode='r') as sz:
                sz.extractall(temp_dir)
        else:
            await message.answer("❌ Неподдерживаемый формат архива. Используйте ZIP, RAR или 7z.", reply_markup=back_kb())
            return

        extracted_files = []
        for root, dirs, files in os.walk(temp_dir):
            for f in files:
                extracted_files.append(os.path.join(root, f))

        if not extracted_files:
            await message.answer("❌ Архив пуст.", reply_markup=back_kb())
            return

        if len(extracted_files) == 1:
            single_path = extracted_files[0]
            await message.answer_document(FSInputFile(single_path), caption=get_translation("archive_unpacked", user_id))
        elif len(extracted_files) <= 5:
            for fpath in extracted_files:
                await message.answer_document(FSInputFile(fpath))
        else:
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for fpath in extracted_files:
                    arcname = os.path.relpath(fpath, temp_dir)
                    zf.write(fpath, arcname)
            zip_buffer.seek(0)
            await message.answer_document(
                BufferedInputFile(zip_buffer.getvalue(), filename="extracted_files.zip"),
                caption=get_translation("archive_unpacked", user_id)
            )
        await message.answer(get_translation("meme_ready", user_id=user_id), reply_markup=back_kb())
        await state.clear()
    except Exception as e:
        logger.error(f"Ошибка распаковки: {e}")
        await message.answer(get_translation("error_general", user_id=user_id), reply_markup=back_kb())
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)