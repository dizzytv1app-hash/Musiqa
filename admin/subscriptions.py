import html
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup, Message

from admin.filters import HasPerm
from database import repo

router = Router()
router.message.filter(HasPerm("subs"))
router.callback_query.filter(HasPerm("subs"))


class AddChannel(StatesGroup):
    waiting = State()


async def edit(cb: CallbackQuery, text: str, kb: InlineKeyboardMarkup):
    try:
        await cb.message.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    except TelegramBadRequest:
        pass


async def menu(cb: CallbackQuery):
    on = await repo.get_setting("force_sub") == "1"
    chans = await repo.list_channels()
    state_text = "✅ yoqilgan" if on else "⛔ o'chirilgan"
    text = f"📢 <b>Majburiy obuna</b>\n\nHolati: {state_text}\nKanallar soni: {len(chans)}"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [B(text="🔕 O'chirish" if on else "🔔 Yoqish", callback_data="adm:subs:toggle")],
        [B(text="➕ Kanal qo'shish", callback_data="adm:subs:add"),
         B(text="📋 Kanallar", callback_data="adm:subs:list")],
        [B(text="⬅️ Orqaga", callback_data="adm:home")],
    ])
    await edit(cb, text, kb)


@router.callback_query(F.data == "adm:subs")
async def open_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await menu(cb)
    await cb.answer()


@router.callback_query(F.data == "adm:subs:toggle")
async def toggle(cb: CallbackQuery):
    on = await repo.get_setting("force_sub") == "1"
    if not on and not await repo.list_channels():
        return await cb.answer("Avval kamida bitta kanal qo'shing.", show_alert=True)
    await repo.set_setting("force_sub", "0" if on else "1")
    await menu(cb)
    await cb.answer("Saqlandi")


@router.callback_query(F.data == "adm:subs:list")
async def list_channels(cb: CallbackQuery, bot: Bot):
    chans = await repo.list_channels()
    if not chans:
        kb = InlineKeyboardMarkup(inline_keyboard=[[B(text="⬅️ Orqaga", callback_data="adm:subs")]])
        await edit(cb, "📋 Kanallar yo'q.", kb)
        return await cb.answer()
    me = await bot.me()
    lines, rows = ["📋 <b>Kanallar</b>\n"], []
    for i, c in enumerate(chans, 1):
        try:
            m = await bot.get_chat_member(c["chat_id"], me.id)
            ok = str(getattr(m.status, "value", m.status)) == "administrator"
        except Exception:
            ok = False
        status = "✅ bot tekshira oladi" if ok else "⚠️ bot admin emas, tekshirib bo'lmaydi"
        lines.append(f"{i}. {html.escape(c['title'] or '-')} — {html.escape(c['link'])}\n    {status}")
        rows.append([B(text=f"🗑 {(c['title'] or 'Kanal')[:30]}", callback_data=f"adm:subs:del:{c['id']}")])
    rows.append([B(text="⬅️ Orqaga", callback_data="adm:subs")])
    await edit(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))
    await cb.answer()


@router.callback_query(F.data.startswith("adm:subs:del:"))
async def delete(cb: CallbackQuery, bot: Bot):
    await repo.remove_channel(int(cb.data.split(":")[3]))
    if not await repo.list_channels():
        await repo.set_setting("force_sub", "0")
    await cb.answer("🗑 O'chirildi")
    await list_channels(cb, bot)


@router.callback_query(F.data == "adm:subs:add")
async def ask_add(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AddChannel.waiting)
    kb = InlineKeyboardMarkup(inline_keyboard=[[B(text="❌ Bekor qilish", callback_data="adm:subs")]])
    await edit(cb, "➕ <b>Kanal qo'shish</b>\n\n1) Botni kanalga <b>admin</b> qiling.\n"
                   "2) Kanaldan istalgan xabarni shu yerga <b>forward</b> qiling, "
                   "yoki kanal @username (yoki t.me havola) yuboring.", kb)
    await cb.answer()


def parse_ref(message: Message):
    origin = message.forward_origin
    if origin is not None and getattr(origin, "type", "") == "channel":
        return origin.chat.id
    text = (message.text or "").strip()
    m = re.search(r"(?:t\.me/|@)([A-Za-z0-9_]{4,})", text)
    if m and not text.startswith("https://t.me/+"):
        return f"@{m.group(1)}"
    if re.fullmatch(r"-100\d+", text):
        return int(text)
    return None


@router.message(AddChannel.waiting)
async def got_channel(message: Message, state: FSMContext, bot: Bot):
    ref = parse_ref(message)
    if ref is None:
        return await message.answer("❌ Tushunmadim. Kanaldan xabar forward qiling yoki @username yuboring.")
    try:
        chat = await bot.get_chat(ref)
    except Exception:
        return await message.answer("❌ Kanal topilmadi. Username'ni tekshiring yoki kanaldan xabar forward qiling.")
    if str(getattr(chat.type, "value", chat.type)) not in ("channel", "supergroup"):
        return await message.answer("❌ Bu kanal yoki supergruppa emas.")
    me = await bot.me()
    try:
        m = await bot.get_chat_member(chat.id, me.id)
        is_admin = str(getattr(m.status, "value", m.status)) == "administrator"
    except Exception:
        is_admin = False
    if not is_admin:
        return await message.answer("⚠️ Bot bu kanalda admin emas. Avval botni admin qiling, so'ng qayta yuboring.")

    link = f"https://t.me/{chat.username}" if chat.username else (chat.invite_link or "")
    if not link:
        try:
            link = await bot.export_chat_invite_link(chat.id)
        except Exception:
            return await message.answer("⚠️ Havola olib bo'lmadi. Botga «havola yaratish» huquqini bering.")
    await repo.add_channel(chat.id, chat.title or str(chat.id), link)
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[[B(text="📢 Majburiy obuna", callback_data="adm:subs")]])
    await message.answer(f"✅ Qo'shildi: <b>{html.escape(chat.title or '')}</b>", reply_markup=kb)
