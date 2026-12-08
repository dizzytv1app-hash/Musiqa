import html

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup, Message

from admin.filters import HasPerm
from database import repo
from keyboards.inline import pager_row
from utils.timeutils import to_local

router = Router()
router.message.filter(HasPerm("users"))
router.callback_query.filter(HasPerm("users"))
PAGE = 10


class Find(StatesGroup):
    waiting = State()


def label(u) -> str:
    name = f"@{u['username']}" if u["username"] else (u["full_name"] or str(u["id"]))
    return f"{'🚫 ' if u['is_blocked'] else ''}{name[:25]} ({u['id']})"


def user_buttons(rows) -> list:
    return [[B(text=label(u), callback_data=f"adm:u:view:{u['id']}")] for u in rows]


async def edit(cb: CallbackQuery, text: str, kb: InlineKeyboardMarkup):
    try:
        await cb.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        pass


@router.callback_query(F.data == "adm:users")
async def menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    total = await repo.users_count()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [B(text="📋 Ro'yxat", callback_data="adm:u:list:0"), B(text="🔎 Qidirish", callback_data="adm:u:find")],
        [B(text="⬅️ Orqaga", callback_data="adm:home")],
    ])
    await edit(cb, f"👥 <b>Foydalanuvchilar</b>\n\nJami: {total}", kb)
    await cb.answer()


@router.callback_query(F.data.startswith("adm:u:list:"))
async def list_users(cb: CallbackQuery):
    total = await repo.users_count()
    if not total:
        await cb.answer("Foydalanuvchi yo'q", show_alert=True)
        return
    pages = (total + PAGE - 1) // PAGE
    page = max(0, min(int(cb.data.split(":")[3]), pages - 1))
    rows = await repo.users_page(PAGE, page * PAGE)
    kb = user_buttons(rows)
    if pages > 1:
        kb.append(pager_row("adm:u:list", page, pages))
    kb.append([B(text="⬅️ Orqaga", callback_data="adm:users")])
    await edit(cb, f"📋 <b>Foydalanuvchilar</b> ({total}) — oxirgi faollik bo'yicha",
               InlineKeyboardMarkup(inline_keyboard=kb))
    await cb.answer()


@router.callback_query(F.data == "adm:u:find")
async def ask_find(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Find.waiting)
    kb = InlineKeyboardMarkup(inline_keyboard=[[B(text="❌ Bekor qilish", callback_data="adm:users")]])
    await edit(cb, "🔎 Telegram ID, @username yoki ism yuboring:", kb)
    await cb.answer()


@router.message(Find.waiting, F.text)
async def got_query(message: Message, state: FSMContext):
    rows = await repo.users_search(message.text)
    if not rows:
        return await message.answer("😕 Topilmadi. Boshqa so'rov yuboring yoki /admin.")
    await state.clear()
    kb = user_buttons(rows) + [[B(text="⬅️ Orqaga", callback_data="adm:users")]]
    await message.answer(f"🔎 Topildi: {len(rows)} ta", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


async def show_user(cb: CallbackQuery, user_id: int):
    u = await repo.get_user(user_id)
    if not u:
        return await cb.answer("Topilmadi", show_alert=True)
    st = await repo.user_stats(user_id)
    is_adm = await repo.is_admin(user_id)
    text = (
        "👤 <b>Foydalanuvchi</b>\n\n"
        f"🆔 ID: <code>{u['id']}</code>\n"
        f"📛 Ism: {html.escape(u['full_name'] or '-')}\n"
        f"🔗 Username: {('@' + html.escape(u['username'])) if u['username'] else '-'}\n"
        f"📅 Ro'yxatdan o'tgan: {to_local(u['created_at'])}\n"
        f"🕒 Oxirgi faollik: {to_local(u['last_active'])}\n"
        f"📥 Yuklamalar: {st['downloads']}\n🔎 Qidiruvlar: {st['searches']}\n💾 Saqlanganlar: {st['saved']}\n"
        f"Holati: {'🚫 bloklangan' if u['is_blocked'] else '✅ faol'}{' (admin)' if is_adm else ''}"
    )
    action = (B(text="✅ Blokdan chiqarish", callback_data=f"adm:u:unblock:{user_id}") if u["is_blocked"]
              else B(text="🚫 Bloklash", callback_data=f"adm:u:block:{user_id}"))
    kb = InlineKeyboardMarkup(inline_keyboard=[[action], [B(text="⬅️ Orqaga", callback_data="adm:users")]])
    await edit(cb, text, kb)


@router.callback_query(F.data.startswith("adm:u:view:"))
async def view(cb: CallbackQuery):
    await show_user(cb, int(cb.data.split(":")[3]))
    await cb.answer()


@router.callback_query(F.data.startswith(("adm:u:block:", "adm:u:unblock:")))
async def block(cb: CallbackQuery):
    parts = cb.data.split(":")
    user_id, blocking = int(parts[3]), parts[2] == "block"
    if blocking and await repo.is_admin(user_id):
        return await cb.answer("Adminni bloklab bo'lmaydi.", show_alert=True)
    await repo.set_blocked(user_id, blocking)
    await show_user(cb, user_id)
    await cb.answer("🚫 Bloklandi" if blocking else "✅ Blokdan chiqarildi")
