from aiogram import types, Router
from aiogram.filters import Command
from db import get_stats

stats_router = Router()
# Замени на свой Telegram user ID, который ты получил от @getmyid_bot
ADMIN_ID = 7806109749 # ← ОБЯЗАТЕЛЬНО ЗАМЕНИ НА СВОЙ!

@stats_router.message(Command("stats"))
@stats_router.message(Command("stat"))
async def cmd_stats(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        await message.reply("❌ Нет доступа.")
        return

    stats, total = get_stats()
    if not stats or total == 0:
        await message.reply("📊 Статистика пока пуста. Зайди в любой модуль и попробуй снова.")
        return

    text = "📊 <b>Статистика использования бота</b>\n\n"
    for module, submods in stats.items():
        text += f"🔹 <b>{module}</b>\n"
        for submodule, count in submods.items():
            text += f"   └ {submodule}: <b>{count}</b>\n"
        text += "\n"
    text += f"📈 <b>Всего событий:</b> {total}"

    await message.reply(text)