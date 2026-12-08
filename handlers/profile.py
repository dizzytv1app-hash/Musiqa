from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from database import repo
from utils.timeutils import to_local

router = Router()


@router.message(Command("profile"))
async def cmd_profile(message: Message):
    u = message.from_user
    row = await repo.get_user(u.id)
    st = await repo.user_stats(u.id)
    await message.answer(
        "👤 <b>Kabinet</b>\n\n"
        f"🆔 Telegram ID: <code>{u.id}</code>\n"
        f"📛 Foydalanuvchi: {('@' + u.username) if u.username else u.full_name}\n"
        f"📅 Ro'yxatdan o'tgan: {to_local(row['created_at'])}\n"
        f"📥 Jami yuklamalar: {st['downloads']}\n"
        f"🔎 Jami qidiruvlar: {st['searches']}\n"
        f"💾 Saqlanganlar: {st['saved']}\n"
        f"🕒 Oxirgi faollik: {to_local(row['last_active'])}"
    )
