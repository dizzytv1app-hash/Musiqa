from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, ChatJoinRequest

from database import repo
from services import subscription

router = Router()


@router.callback_query(F.data == "sub:check")
async def check(cb: CallbackQuery, bot: Bot):
    missing = await subscription.missing_channels(bot, cb.from_user.id, use_cache=False)
    if missing:
        names = ", ".join(c["title"] or "kanal" for c in missing)
        return await cb.answer(f"❌ Hali obuna bo'lmagansiz: {names}", show_alert=True)
    try:
        await cb.message.delete()
    except Exception:
        pass
    await cb.message.answer("✅ Rahmat! Endi botdan foydalanishingiz mumkin.\n\n"
                            "Media havolasini yuboring yoki musiqa nomini yozing.")
    await cb.answer()


@router.chat_join_request()
async def on_join_request(req: ChatJoinRequest):
    """Zayafkani QABUL QILMAYDI va rad etmaydi: faqat majburiy obuna kanallari uchun kelganini yozib qo'yadi."""
    if any(c["chat_id"] == req.chat.id for c in await repo.list_channels()):
        await repo.add_join_request(req.chat.id, req.from_user.id)
