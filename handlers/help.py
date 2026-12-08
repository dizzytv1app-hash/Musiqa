import html
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup, Message
from database import repo

router = Router()


class Report(StatesGroup):
    waiting = State()


HELP = (
    "❓ <b>Yordam</b>\n\n"
    "<b>Media yuklash:</b> Instagram, TikTok, YouTube, Facebook yoki Pinterest havolasini yuboring. "
    "Bot sifat/formatlarni ko'rsatadi, siz tanlaysiz.\n\n"
    "<b>Musiqa qidirish:</b> qo'shiq yoki ijrochi nomini yozing. 10 tagacha natija chiqadi, "
    "keraklisini tugma bilan tanlang.\n\n"
    "<b>Shazam:</b> audio, video, ovozli xabar yoki video xabar yuboring, bot qo'shiqni aniqlaydi.\n\n"
    "<b>Buyruqlar:</b>\n"
    "/saved — saqlanganlar\n/history — tarix\n/profile — kabinet\n/settings — sozlamalar\n\n"
    "Faqat ochiq (hammaga ko'rinadigan) kontent yuklanadi. Yopiq akkauntlar ishlamaydi."
)


@router.message(Command("help"))
async def cmd_help(message: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[[B(text="🐞 Xatolik haqida xabar berish", callback_data="help:report")]])
    await message.answer(HELP, reply_markup=kb)


@router.callback_query(F.data == "help:report")
async def ask_report(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Report.waiting)
    await cb.message.answer("✍️ Xatolikni yozib yuboring. Bekor qilish: /cancel")
    await cb.answer()


@router.message(Report.waiting, F.text.startswith("/"))
async def cancel_report(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi. Buyruqni qayta yuboring.")


@router.message(Report.waiting, F.text)
async def got_report(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    u = message.from_user
    text = (f"🐞 <b>Xatolik xabari</b>\nID: <code>{u.id}</code> @{u.username or '-'}\n\n"
            f"{html.escape(message.text)[:3000]}")
    for admin_id in await repo.admin_ids():
        try:
            await bot.send_message(admin_id, text)
        except Exception:
            pass
    await message.answer("✅ Rahmat, xabaringiz adminlarga yuborildi.")
