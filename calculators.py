import logging
from aiogram import types, Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.utils.keyboard import ReplyKeyboardMarkup, KeyboardButton
from db import log_event
from translate import get_translation

logger = logging.getLogger(__name__)

calc_router = Router()

class CalcStates(StatesGroup):
    mortgage_loan_amount = State()
    mortgage_rate = State()
    mortgage_term = State()
    tax_type = State()
    tax_amount = State()
    deposit_amount = State()
    deposit_rate = State()
    deposit_term = State()
    calorie_gender = State()
    calorie_age = State()
    calorie_weight = State()
    calorie_height = State()
    calorie_activity = State()
    unit_category = State()
    unit_from = State()
    unit_to = State()
    unit_value = State()
    tip_amount = State()
    tip_percent = State()
    tip_persons = State()

# ───────────────── Клавиатуры ─────────────────
def calc_main_kb(user_id: int):
    """Главное меню калькуляторов (Reply) с переводом."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("calc_mortgage", user_id)),
             KeyboardButton(text=get_translation("calc_tax", user_id))],
            [KeyboardButton(text=get_translation("calc_deposit", user_id)),
             KeyboardButton(text=get_translation("calc_calories", user_id))],
            [KeyboardButton(text=get_translation("calc_units", user_id)),
             KeyboardButton(text=get_translation("calc_tip", user_id))],
            [KeyboardButton(text=get_translation("main_menu", user_id))]
        ],
        resize_keyboard=True
    )

def back_kb():
    """Универсальная клавиатура для шагов FSM: Назад + Главное меню."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔙 Назад (Калькулятор)"), KeyboardButton(text="🏠 Главное меню")],
        ],
        resize_keyboard=True
    )

# ───────────────── Вход в модуль ─────────────────
@calc_router.message(lambda msg: msg.text == get_translation("calculators", msg.from_user.id))
async def enter_calc(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("calc_menu", user_id=user_id), reply_markup=calc_main_kb(user_id))

# ───────────────── Навигация ─────────────────
@calc_router.message(F.text == "🔙 Назад (Калькулятор)")
async def back_to_calc_menu(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await message.answer(get_translation("calc_menu", user_id=user_id), reply_markup=calc_main_kb(user_id))

@calc_router.message(F.text == "🏠 Главное меню")
async def go_main_from_calc(message: types.Message, state: FSMContext):
    await state.clear()
    from main import get_main_kb
    user_id = message.from_user.id
    await message.answer(get_translation("main_menu", user_id=user_id), reply_markup=get_main_kb(user_id))

# ───────────────── Ипотека ─────────────────
@calc_router.message(lambda msg: msg.text == get_translation("calc_mortgage", msg.from_user.id))
async def mortgage_start(message: types.Message, state: FSMContext):
    log_event("Калькуляторы", "Ипотечный калькулятор", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("mortgage_amount_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(CalcStates.mortgage_loan_amount)

@calc_router.message(StateFilter(CalcStates.mortgage_loan_amount), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def mortgage_amount(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text.replace(",", "."))
        if amount <= 0: raise ValueError
        await state.update_data(loan_amount=amount)
        await message.answer(get_translation("mortgage_rate_prompt", user_id=message.from_user.id), reply_markup=back_kb())
        await state.set_state(CalcStates.mortgage_rate)
    except ValueError:
        await message.answer(get_translation("error_positive_number", user_id=message.from_user.id))

@calc_router.message(StateFilter(CalcStates.mortgage_rate), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def mortgage_rate(message: types.Message, state: FSMContext):
    try:
        rate = float(message.text.replace(",", "."))
        if rate <= 0: raise ValueError
        await state.update_data(rate=rate)
        await message.answer(get_translation("mortgage_term_prompt", user_id=message.from_user.id), reply_markup=back_kb())
        await state.set_state(CalcStates.mortgage_term)
    except ValueError:
        await message.answer(get_translation("error_positive_number", user_id=message.from_user.id))

@calc_router.message(StateFilter(CalcStates.mortgage_term), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def mortgage_term(message: types.Message, state: FSMContext):
    try:
        years = int(message.text)
        if years <= 0: raise ValueError
        data = await state.get_data()
        P = data["loan_amount"]
        annual_rate = data["rate"]
        r = annual_rate / 100 / 12
        n = years * 12
        if r == 0:
            monthly = P / n
        else:
            monthly = P * (r * (1 + r) ** n) / ((1 + r) ** n - 1)
        total = monthly * n
        overpayment = total - P
        text = get_translation("mortgage_result", user_id=message.from_user.id).format(
            monthly=f"{monthly:,.2f}",
            overpayment=f"{overpayment:,.2f}",
            total=f"{total:,.2f}"
        )
        await message.answer(text, reply_markup=back_kb())
        await state.clear()
    except ValueError:
        await message.answer(get_translation("error_integer", user_id=message.from_user.id))

# ───────────────── Налоги ─────────────────
@calc_router.message(lambda msg: msg.text == get_translation("calc_tax", msg.from_user.id))
async def tax_start(message: types.Message, state: FSMContext):
    log_event("Калькуляторы", "Налоговый калькулятор", message.from_user.id)
    user_id = message.from_user.id
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("tax_ndfl", user_id)),
             KeyboardButton(text=get_translation("tax_nds", user_id))],
            [KeyboardButton(text=get_translation("tax_usn6", user_id)),
             KeyboardButton(text=get_translation("tax_usn15", user_id))],
            [KeyboardButton(text="🔙 Назад (Калькулятор)"), KeyboardButton(text="🏠 Главное меню")],
        ],
        resize_keyboard=True
    )
    await message.answer(get_translation("tax_type_prompt", user_id=user_id), reply_markup=kb)
    await state.set_state(CalcStates.tax_type)

@calc_router.message(StateFilter(CalcStates.tax_type), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def tax_type_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    tax_map = {
        get_translation("tax_ndfl", user_id): "ndfl",
        get_translation("tax_nds", user_id): "nds",
        get_translation("tax_usn6", user_id): "usn6",
        get_translation("tax_usn15", user_id): "usn15"
    }
    tax_type = tax_map.get(message.text)
    if not tax_type:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(tax_type=tax_type)
    await message.answer(get_translation("tax_amount_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(CalcStates.tax_amount)

@calc_router.message(StateFilter(CalcStates.tax_amount), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def tax_amount(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        amount = float(message.text.replace(",", "."))
        if amount <= 0: raise ValueError
        data = await state.get_data()
        tax_type = data["tax_type"]
        rates = {"ndfl": 13, "nds": 20, "usn6": 6, "usn15": 15}
        rate = rates.get(tax_type, 13)
        tax = amount * rate / 100
        names = {
            "ndfl": get_translation("tax_ndfl", user_id),
            "nds": get_translation("tax_nds", user_id),
            "usn6": get_translation("tax_usn6", user_id),
            "usn15": get_translation("tax_usn15", user_id)
        }
        text = get_translation("tax_result", user_id=user_id).format(
            name=names[tax_type],
            amount=f"{amount:,.2f}",
            rate=rate,
            tax=f"{tax:,.2f}"
        )
        await message.answer(text, reply_markup=back_kb())
        await state.clear()
    except ValueError:
        await message.answer(get_translation("error_valid_amount", user_id=user_id))

# ───────────────── Вклад ─────────────────
@calc_router.message(lambda msg: msg.text == get_translation("calc_deposit", msg.from_user.id))
async def deposit_start(message: types.Message, state: FSMContext):
    log_event("Калькуляторы", "Калькулятор вклада", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("deposit_amount_prompt", user_id=user_id), reply_markup=back_kb())
    await state.set_state(CalcStates.deposit_amount)

@calc_router.message(StateFilter(CalcStates.deposit_amount), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def deposit_amount(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text.replace(",", "."))
        if amount <= 0: raise ValueError
        await state.update_data(amount=amount)
        await message.answer(get_translation("deposit_rate_prompt", user_id=message.from_user.id), reply_markup=back_kb())
        await state.set_state(CalcStates.deposit_rate)
    except ValueError:
        await message.answer(get_translation("error_positive_number", user_id=message.from_user.id))

@calc_router.message(StateFilter(CalcStates.deposit_rate), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def deposit_rate(message: types.Message, state: FSMContext):
    try:
        rate = float(message.text.replace(",", "."))
        if rate <= 0: raise ValueError
        await state.update_data(rate=rate)
        await message.answer(get_translation("deposit_term_prompt", user_id=message.from_user.id), reply_markup=back_kb())
        await state.set_state(CalcStates.deposit_term)
    except ValueError:
        await message.answer(get_translation("error_positive_number", user_id=message.from_user.id))

@calc_router.message(StateFilter(CalcStates.deposit_term), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def deposit_term(message: types.Message, state: FSMContext):
    try:
        months = int(message.text)
        if months <= 0: raise ValueError
        data = await state.get_data()
        P = data["amount"]
        annual_rate = data["rate"]
        r = annual_rate / 100 / 12
        total = P * (1 + r) ** months
        profit = total - P
        text = get_translation("deposit_result", user_id=message.from_user.id).format(
            P=f"{P:,.2f}",
            annual_rate=annual_rate,
            months=months,
            total=f"{total:,.2f}",
            profit=f"{profit:,.2f}"
        )
        await message.answer(text, reply_markup=back_kb())
        await state.clear()
    except ValueError:
        await message.answer(get_translation("error_integer", user_id=message.from_user.id))

# ───────────────── Калории ─────────────────
@calc_router.message(lambda msg: msg.text == get_translation("calc_calories", msg.from_user.id))
async def calorie_start(message: types.Message, state: FSMContext):
    log_event("Калькуляторы", "Норма калорий", message.from_user.id)
    user_id = message.from_user.id
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("male", user_id)),
             KeyboardButton(text=get_translation("female", user_id))],
            [KeyboardButton(text="🔙 Назад (Калькулятор)"), KeyboardButton(text="🏠 Главное меню")],
        ],
        resize_keyboard=True
    )
    await message.answer(get_translation("choose_gender", user_id=user_id), reply_markup=kb)
    await state.set_state(CalcStates.calorie_gender)

@calc_router.message(StateFilter(CalcStates.calorie_gender), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def calorie_gender_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if message.text == get_translation("male", user_id):
        await state.update_data(gender="male")
    elif message.text == get_translation("female", user_id):
        await state.update_data(gender="female")
    else:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await message.answer(get_translation("enter_age", user_id=user_id), reply_markup=back_kb())
    await state.set_state(CalcStates.calorie_age)

@calc_router.message(StateFilter(CalcStates.calorie_age), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def calorie_age(message: types.Message, state: FSMContext):
    try:
        age = int(message.text)
        if age <= 0: raise ValueError
        await state.update_data(age=age)
        await message.answer(get_translation("enter_weight", user_id=message.from_user.id), reply_markup=back_kb())
        await state.set_state(CalcStates.calorie_weight)
    except ValueError:
        await message.answer(get_translation("error_integer", user_id=message.from_user.id))

@calc_router.message(StateFilter(CalcStates.calorie_weight), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def calorie_weight(message: types.Message, state: FSMContext):
    try:
        weight = float(message.text.replace(",", "."))
        if weight <= 0: raise ValueError
        await state.update_data(weight=weight)
        await message.answer(get_translation("enter_height", user_id=message.from_user.id), reply_markup=back_kb())
        await state.set_state(CalcStates.calorie_height)
    except ValueError:
        await message.answer(get_translation("error_positive_number", user_id=message.from_user.id))

@calc_router.message(StateFilter(CalcStates.calorie_height), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def calorie_height(message: types.Message, state: FSMContext):
    try:
        height = float(message.text.replace(",", "."))
        if height <= 0: raise ValueError
        await state.update_data(height=height)
        user_id = message.from_user.id
        kb = ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text=get_translation("sedentary", user_id)),
                 KeyboardButton(text=get_translation("light", user_id))],
                [KeyboardButton(text=get_translation("moderate", user_id)),
                 KeyboardButton(text=get_translation("active", user_id))],
                [KeyboardButton(text=get_translation("extreme", user_id))],
                [KeyboardButton(text="🔙 Назад (Калькулятор)"), KeyboardButton(text="🏠 Главное меню")],
            ],
            resize_keyboard=True
        )
        await message.answer(get_translation("choose_activity", user_id=user_id), reply_markup=kb)
        await state.set_state(CalcStates.calorie_activity)
    except ValueError:
        await message.answer(get_translation("error_positive_number", user_id=message.from_user.id))

@calc_router.message(StateFilter(CalcStates.calorie_activity), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def calorie_activity_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    act_map = {
        get_translation("sedentary", user_id): 1.2,
        get_translation("light", user_id): 1.375,
        get_translation("moderate", user_id): 1.55,
        get_translation("active", user_id): 1.725,
        get_translation("extreme", user_id): 1.9
    }
    activity = act_map.get(message.text)
    if activity is None:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    data = await state.get_data()
    gender = data["gender"]
    age = data["age"]
    weight = data["weight"]
    height = data["height"]
    if gender == "male":
        bmr = 10 * weight + 6.25 * height - 5 * age + 5
    else:
        bmr = 10 * weight + 6.25 * height - 5 * age - 161
    calories = round(bmr * activity)
    text = get_translation("calorie_result", user_id=user_id).format(
        gender=get_translation("male", user_id) if gender == "male" else get_translation("female", user_id),
        age=age,
        weight=weight,
        height=height,
        activity=activity,
        bmr=round(bmr),
        calories=calories
    )
    await message.answer(text, reply_markup=back_kb())
    await state.clear()

# ───────────────── Конвертер единиц ─────────────────
@calc_router.message(lambda msg: msg.text == get_translation("calc_units", msg.from_user.id))
async def units_start(message: types.Message, state: FSMContext):
    log_event("Калькуляторы", "Конвертер единиц", message.from_user.id)
    user_id = message.from_user.id
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_translation("unit_length", user_id)),
             KeyboardButton(text=get_translation("unit_weight", user_id))],
            [KeyboardButton(text=get_translation("unit_temperature", user_id)),
             KeyboardButton(text=get_translation("unit_area", user_id))],
            [KeyboardButton(text=get_translation("unit_volume", user_id))],
            [KeyboardButton(text="🔙 Назад (Калькулятор)"), KeyboardButton(text="🏠 Главное меню")],
        ],
        resize_keyboard=True
    )
    await message.answer(get_translation("choose_category", user_id=user_id), reply_markup=kb)
    await state.set_state(CalcStates.unit_category)

@calc_router.message(StateFilter(CalcStates.unit_category), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def unit_category_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    cat_map = {
        get_translation("unit_length", user_id): "length",
        get_translation("unit_weight", user_id): "weight",
        get_translation("unit_temperature", user_id): "temp",
        get_translation("unit_area", user_id): "area",
        get_translation("unit_volume", user_id): "volume"
    }
    cat = cat_map.get(message.text)
    if not cat:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(category=cat)
    units = {
        "length": ["meters", "kilometers", "centimeters", "miles", "feet", "inches"],
        "weight": ["kilograms", "grams", "pounds", "ounces"],
        "temp": ["celsius", "fahrenheit", "kelvin"],
        "area": ["sq_meters", "sq_kilometers", "hectares", "acres"],
        "volume": ["liters", "milliliters", "gallons_us", "cubic_meters"]
    }
    buttons = []
    for u in units[cat]:
        buttons.append([KeyboardButton(text=get_translation(u, user_id))])
    buttons.append([KeyboardButton(text="🔙 Назад (Калькулятор)"), KeyboardButton(text="🏠 Главное меню")])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await message.answer(get_translation("source_unit", user_id=user_id), reply_markup=kb)
    await state.set_state(CalcStates.unit_from)

@calc_router.message(StateFilter(CalcStates.unit_from), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def unit_from_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    from_unit = message.text
    data = await state.get_data()
    cat = data["category"]
    unit_keys = {
        "length": ["meters", "kilometers", "centimeters", "miles", "feet", "inches"],
        "weight": ["kilograms", "grams", "pounds", "ounces"],
        "temp": ["celsius", "fahrenheit", "kelvin"],
        "area": ["sq_meters", "sq_kilometers", "hectares", "acres"],
        "volume": ["liters", "milliliters", "gallons_us", "cubic_meters"]
    }
    reverse_map = {get_translation(key, user_id): key for key in unit_keys[cat]}
    if from_unit not in reverse_map:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(from_unit=reverse_map[from_unit])
    buttons = []
    for key in unit_keys[cat]:
        if key != reverse_map[from_unit]:
            buttons.append([KeyboardButton(text=get_translation(key, user_id))])
    buttons.append([KeyboardButton(text="🔙 Назад (Калькулятор)"), KeyboardButton(text="🏠 Главное меню")])
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await message.answer(get_translation("target_unit", user_id=user_id), reply_markup=kb)
    await state.set_state(CalcStates.unit_to)

@calc_router.message(StateFilter(CalcStates.unit_to), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def unit_to_chosen(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    to_unit = message.text
    data = await state.get_data()
    cat = data["category"]
    from_unit = data["from_unit"]
    unit_keys = {
        "length": ["meters", "kilometers", "centimeters", "miles", "feet", "inches"],
        "weight": ["kilograms", "grams", "pounds", "ounces"],
        "temp": ["celsius", "fahrenheit", "kelvin"],
        "area": ["sq_meters", "sq_kilometers", "hectares", "acres"],
        "volume": ["liters", "milliliters", "gallons_us", "cubic_meters"]
    }
    reverse_map = {get_translation(key, user_id): key for key in unit_keys[cat]}
    if to_unit not in reverse_map or reverse_map[to_unit] == from_unit:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(to_unit=reverse_map[to_unit])
    await message.answer(get_translation("enter_value", user_id=user_id).format(unit=to_unit), reply_markup=back_kb())
    await state.set_state(CalcStates.unit_value)

@calc_router.message(StateFilter(CalcStates.unit_value), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def unit_convert(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        value = float(message.text.replace(",", "."))
        data = await state.get_data()
        from_u = data["from_unit"]
        to_u = data["to_unit"]
        cat = data["category"]
        base = {
            "length": {"meters": 1, "kilometers": 1000, "centimeters": 0.01, "miles": 1609.34, "feet": 0.3048, "inches": 0.0254},
            "weight": {"kilograms": 1, "grams": 0.001, "pounds": 0.453592, "ounces": 0.0283495},
            "temp": None,
            "area": {"sq_meters": 1, "sq_kilometers": 1e6, "hectares": 10000, "acres": 4046.86},
            "volume": {"liters": 1, "milliliters": 0.001, "gallons_us": 3.78541, "cubic_meters": 1000},
        }
        if cat == "temp":
            if from_u == "celsius":
                if to_u == "fahrenheit": result = value * 9/5 + 32
                elif to_u == "kelvin": result = value + 273.15
                else: result = value
            elif from_u == "fahrenheit":
                if to_u == "celsius": result = (value - 32) * 5/9
                elif to_u == "kelvin": result = (value - 32) * 5/9 + 273.15
                else: result = value
            elif from_u == "kelvin":
                if to_u == "celsius": result = value - 273.15
                elif to_u == "fahrenheit": result = (value - 273.15) * 9/5 + 32
                else: result = value
        else:
            table = base[cat]
            base_val = value * table[from_u]
            result = base_val / table[to_u]
        from_display = get_translation(from_u, user_id)
        to_display = get_translation(to_u, user_id)
        await message.answer(
            get_translation("unit_result", user_id=user_id).format(value=value, from_unit=from_display, result=f"{result:.4f}", to_unit=to_display),
            reply_markup=back_kb()
        )
        await state.clear()
    except ValueError:
        await message.answer(get_translation("error_positive_number", user_id=user_id))

# ───────────────── Чаевые ─────────────────
@calc_router.message(lambda msg: msg.text == get_translation("calc_tip", msg.from_user.id))
async def tip_start(message: types.Message, state: FSMContext):
    log_event("Калькуляторы", "Чаевые и счёт", message.from_user.id)
    user_id = message.from_user.id
    await message.answer(get_translation("enter_bill_amount", user_id=user_id), reply_markup=back_kb())
    await state.set_state(CalcStates.tip_amount)

@calc_router.message(StateFilter(CalcStates.tip_amount), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def tip_amount(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        amount = float(message.text.replace(",", "."))
        if amount <= 0: raise ValueError
        await state.update_data(bill=amount)
        kb = ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text="10%"), KeyboardButton(text="15%")],
                [KeyboardButton(text="20%"), KeyboardButton(text=get_translation("custom_percent", user_id))],
                [KeyboardButton(text="🔙 Назад (Калькулятор)"), KeyboardButton(text="🏠 Главное меню")],
            ],
            resize_keyboard=True
        )
        await message.answer(get_translation("choose_tip_percent", user_id=user_id), reply_markup=kb)
        await state.set_state(CalcStates.tip_percent)
    except ValueError:
        await message.answer(get_translation("error_valid_amount", user_id=user_id))

@calc_router.message(StateFilter(CalcStates.tip_percent), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def tip_percent(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    choice = message.text
    if choice == get_translation("custom_percent", user_id):
        await message.answer(get_translation("enter_custom_percent", user_id=user_id), reply_markup=back_kb())
        await state.set_state(CalcStates.tip_percent)
        return
    perc_map = {"10%": 10, "15%": 15, "20%": 20}
    perc = perc_map.get(choice)
    if perc is None:
        await message.answer(get_translation("error_choose_option", user_id=user_id))
        return
    await state.update_data(perc=perc)
    await message.answer(get_translation("enter_persons", user_id=user_id), reply_markup=back_kb())
    await state.set_state(CalcStates.tip_persons)

@calc_router.message(StateFilter(CalcStates.tip_persons), ~F.text.in_(["🔙 Назад (Калькулятор)", "🏠 Главное меню"]))
async def tip_persons(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        persons = int(message.text)
        if persons <= 0: raise ValueError
        data = await state.get_data()
        bill = data["bill"]
        perc = data["perc"]
        tip_amount = bill * perc / 100
        total = bill + tip_amount
        per_person = total / persons
        text = get_translation("tip_result", user_id=user_id).format(
            bill=f"{bill:,.2f}",
            perc=perc,
            tip_amount=f"{tip_amount:,.2f}",
            total=f"{total:,.2f}",
            persons=persons,
            per_person=f"{per_person:,.2f}"
        )
        await message.answer(text, reply_markup=back_kb())
        await state.clear()
    except ValueError:
        await message.answer(get_translation("error_integer", user_id=user_id))