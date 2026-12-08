from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from database import repo
from keyboards.inline import settings_kb

router = Router()

TEXT = "⚙️ <b>Sozlamalar</b>"


@router.message(Command("settings"))
async def cmd_settings(message: Message):
    row = await repo.get_user(message.from_user.id)
    await message.answer(TEXT, reply_markup=settings_kb(bool(row["notifications"]), row["audio_quality"]))


@router.callback_query(F.data.in_({"set:notif", "set:quality"}))
async def change(cb: CallbackQuery):
    if cb.data == "set:notif":
        await repo.toggle_notifications(cb.from_user.id)
    else:
        await repo.cycle_quality(cb.from_user.id)
    row = await repo.get_user(cb.from_user.id)
    try:
        await cb.message.edit_reply_markup(
            reply_markup=settings_kb(bool(row["notifications"]), row["audio_quality"]))
    except TelegramBadRequest:
        pass
    await cb.answer("✅ Saqlandi")


@router.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery):
    await cb.answer()
