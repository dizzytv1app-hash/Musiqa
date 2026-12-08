import time
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message
import config
from database import repo
from keyboards.inline import subscription_kb
from services import subscription


class BaseGuard(BaseMiddleware):
    """Foydalanuvchini ro'yxatga oladi, spamni cheklaydi, bloklangan/texnik ish rejimini tekshiradi."""

    def __init__(self):
        self._last: dict[int, float] = {}

    async def _reply(self, event, text: str):
        if isinstance(event, CallbackQuery):
            await event.answer(text, show_alert=True)
        elif isinstance(event, Message):
            await event.answer(text)

    async def _prompt(self, event, channels):
        text = ("📢 Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling, "
                "so'ng «✅ Tekshirish» tugmasini bosing:")
        if isinstance(event, CallbackQuery):
            await event.answer()
            msg = event.message
        else:
            msg = event
        await msg.answer(text, reply_markup=subscription_kb(channels))

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user is None or user.is_bot:
            return await handler(event, data)

        now = time.monotonic()
        if now - self._last.get(user.id, 0) < config.RATE_LIMIT_SECONDS:
            if isinstance(event, CallbackQuery):
                await event.answer("⏳ Sekinroq, iltimos.")
            return
        self._last[user.id] = now
        if len(self._last) > 20000:
            cutoff = now - 60
            self._last = {k: v for k, v in self._last.items() if v > cutoff}

        await repo.upsert_user(user)
        row = await repo.get_user(user.id)
        admin = await repo.is_admin(user.id)
        data["is_admin"] = admin

        if row["is_blocked"] and not admin:
            return await self._reply(event, "🚫 Siz botdan foydalanishdan chetlatilgansiz.")

        if not admin:
            if await repo.get_setting("paused") == "1":
                return await self._reply(event, "⏸ Bot vaqtincha to'xtatilgan.")
            if await repo.get_setting("maintenance") == "1":
                msg = await repo.get_setting("service_message")
                return await self._reply(event, msg or "🛠 Texnik ishlar olib borilmoqda. Keyinroq urinib ko'ring.")

        if not admin and await repo.get_setting("force_sub") == "1":
            is_check = isinstance(event, CallbackQuery) and event.data == "sub:check"
            if not is_check:
                missing = await subscription.missing_channels(data["bot"], user.id)
                if missing:
                    return await self._prompt(event, missing)

        return await handler(event, data)
