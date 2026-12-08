import html

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup, Message

import config
from admin.filters import HasPerm
from database import repo

router = Router()
router.message.filter(HasPerm("settings"))
router.callback_query.filter(HasPerm("settings"))


class ServiceMsg(StatesGroup):
    waiting = State()


async def edit(cb: CallbackQuery, text: str, kb: InlineKeyboardMarkup):
    try:
        await cb.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        pass


async def show(cb: CallbackQuery):
    paused = await repo.get_setting("paused") == "1"
    maint = await repo.get_setting("maintenance") == "1"
    msg = await repo.get_setting("service_message")
    text = (
        "⚙️ <b>Bot sozlamalari</b>\n\n"
        f"⏸ Bot to'xtatilgan: {'<b>HA</b>' if paused else 'yo`q'}\n"
        f"🛠 Texnik ish rejimi: {'<b>YOQILGAN</b>' if maint else 'o`chirilgan'}\n"
        f"📝 Xizmat xabari: {html.escape(msg) if msg else '—'}\n\n"
        "Adminlarga bot har doim ishlaydi."
    ).replace("`", "'")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [B(text="▶️ Botni yoqish" if paused else "⏸ Botni to'xtatish", callback_data="adm:set:pause")],
        [B(text="🛠 Texnik ishni o'chirish" if maint else "🛠 Texnik ish rejimi", callback_data="adm:set:maint")],
        [B(text="📝 Xizmat xabari", callback_data="adm:set:msg"), B(text="📋 Konfiguratsiya", callback_data="adm:set:cfg")],
        [B(text="⬅️ Orqaga", callback_data="adm:home")],
    ])
    await edit(cb, text, kb)


@router.callback_query(F.data == "adm:set")
async def open_settings(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb)
    await cb.answer()


@router.callback_query(F.data.in_({"adm:set:pause", "adm:set:maint"}))
async def toggle(cb: CallbackQuery):
    key = "paused" if cb.data.endswith("pause") else "maintenance"
    await repo.set_setting(key, "0" if await repo.get_setting(key) == "1" else "1")
    await show(cb)
    await cb.answer("Saqlandi")


@router.callback_query(F.data == "adm:set:msg")
async def ask_msg(cb: CallbackQuery, state: FSMContext):
    await state.set_state(ServiceMsg.waiting)
    await edit(cb, "📝 Texnik ish paytida foydalanuvchilarga ko'rsatiladigan xabarni yuboring (500 belgigacha).\n"
                   "Tozalash uchun «-» yuboring.",
               InlineKeyboardMarkup(inline_keyboard=[[B(text="❌ Bekor qilish", callback_data="adm:set")]]))
    await cb.answer()


@router.message(ServiceMsg.waiting, F.text)
async def got_msg(message: Message, state: FSMContext):
    text = message.text.strip()
    if len(text) > 500:
        return await message.answer("✂️ Qisqaroq yozing (500 belgigacha).")
    await repo.set_setting("service_message", "" if text == "-" else text)
    await state.clear()
    await message.answer("✅ Saqlandi. /admin → Bot sozlamalari")


@router.callback_query(F.data == "adm:set:cfg")
async def cfg(cb: CallbackQuery):
    text = (
        "📋 <b>Konfiguratsiya</b> (faqat ko'rish)\n\n"
        f"Fayl limiti: {config.MAX_FILE_MB} MB\n"
        f"So'rovlar oralig'i: {config.RATE_LIMIT_SECONDS} s\n"
        f"Bir vaqtda yuklamalar: {config.MAX_CONCURRENT_DOWNLOADS}\n"
        f"Vaqt mintaqasi: {config.TZ.key}\n"
        f"Super adminlar (.env): {len(config.SUPER_ADMIN_IDS)} ta\n\n"
        "Bularni o'zgartirish uchun Render'dagi muhit o'zgaruvchilarini (Environment) tahrirlang."
    )
    await edit(cb, text, InlineKeyboardMarkup(inline_keyboard=[[B(text="⬅️ Orqaga", callback_data="adm:set")]]))
    await cb.answer()
