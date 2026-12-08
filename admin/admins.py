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
router.message.filter(HasPerm("super"))      # faqat Super Admin
router.callback_query.filter(HasPerm("super"))

PERMS = [("stats", "📊 Statistika"), ("users", "👥 Foydalanuvchilar"), ("broadcast", "📣 Xabar yuborish"),
         ("sources", "🌐 Media manbalari"), ("music", "🎵 Musiqa tizimi"), ("subs", "📢 Majburiy obuna"),
         ("settings", "⚙️ Bot sozlamalari")]


class AddAdmin(StatesGroup):
    waiting = State()


def kb(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def name_of(uid: int) -> str:
    u = await repo.get_user(uid)
    if u and u["username"]:
        return f"@{u['username']}"
    return (u["full_name"] if u and u["full_name"] else "") or str(uid)


async def edit(cb: CallbackQuery, text: str, markup: InlineKeyboardMarkup):
    try:
        await cb.message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest:
        pass


async def list_view():
    admins = await repo.list_admins()
    rows = [[B(text=f"{'👑' if a['is_super'] else '👤'} {(await name_of(a['user_id']))[:25]} ({a['user_id']})",
               callback_data=f"adm:a:v:{a['user_id']}")] for a in admins]
    rows.append([B(text="➕ Admin qo'shish", callback_data="adm:a:add")])
    rows.append([B(text="⬅️ Orqaga", callback_data="adm:home")])
    return f"👑 <b>Adminlar</b> ({len(admins)})", kb(rows)


async def admin_view(uid: int):
    a = await repo.get_admin(uid)
    if not a:
        return "Admin topilmadi.", kb([[B(text="⬅️ Orqaga", callback_data="adm:adm")]])
    locked = uid in config.SUPER_ADMIN_IDS
    perms = set((a["perms"] or "").split(","))
    text = f"{'👑 Super Admin' if a['is_super'] else '👤 Admin'}: {html.escape(await name_of(uid))} (<code>{uid}</code>)"
    rows = []
    if a["is_super"]:
        text += "\n\nSuper Admin barcha huquqlarga ega."
    else:
        text += "\n\nHuquqlarni belgilang:"
        rows += [[B(text=f"{'✅' if p in perms else '⬜'} {label}", callback_data=f"adm:a:p:{uid}:{p}")]
                 for p, label in PERMS]
    if locked:
        text += "\n\n🔒 Bu admin .env da belgilangan, uni bu yerdan o'zgartirib bo'lmaydi."
    else:
        rows.append([B(text="🔻 Super Adminlikdan olish" if a["is_super"] else "👑 Super Admin qilish",
                       callback_data=f"adm:a:s:{uid}")])
        rows.append([B(text="🗑 Adminlikdan olib tashlash", callback_data=f"adm:a:d:{uid}")])
    rows.append([B(text="⬅️ Orqaga", callback_data="adm:adm")])
    return text, kb(rows)


@router.callback_query(F.data == "adm:adm")
async def open_admins(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    text, markup = await list_view()
    await edit(cb, text, markup)
    await cb.answer()


@router.callback_query(F.data.startswith("adm:a:v:"))
async def view(cb: CallbackQuery):
    text, markup = await admin_view(int(cb.data.split(":")[3]))
    await edit(cb, text, markup)
    await cb.answer()


@router.callback_query(F.data.startswith("adm:a:p:"))
async def toggle_perm(cb: CallbackQuery):
    _, _, _, uid, perm = cb.data.split(":")
    if perm in dict(PERMS):
        await repo.toggle_perm(int(uid), perm)
    text, markup = await admin_view(int(uid))
    await edit(cb, text, markup)
    await cb.answer("Saqlandi")


@router.callback_query(F.data.startswith("adm:a:s:"))
async def toggle_super(cb: CallbackQuery):
    uid = int(cb.data.split(":")[3])
    a = await repo.get_admin(uid)
    if not a or uid in config.SUPER_ADMIN_IDS:
        return await cb.answer("Bu adminni o'zgartirib bo'lmaydi.", show_alert=True)
    if a["is_super"] and await repo.count_supers() <= 1:
        return await cb.answer("Oxirgi Super Adminni olib bo'lmaydi.", show_alert=True)
    await repo.set_super(uid, not a["is_super"])
    text, markup = await admin_view(uid)
    await edit(cb, text, markup)
    await cb.answer("Saqlandi")


@router.callback_query(F.data.startswith("adm:a:d:"))
async def ask_delete(cb: CallbackQuery):
    uid = int(cb.data.split(":")[3])
    a = await repo.get_admin(uid)
    if not a or uid in config.SUPER_ADMIN_IDS:
        return await cb.answer("Bu adminni o'chirib bo'lmaydi.", show_alert=True)
    if uid == cb.from_user.id:
        return await cb.answer("O'zingizni o'chira olmaysiz.", show_alert=True)
    if a["is_super"] and await repo.count_supers() <= 1:
        return await cb.answer("Oxirgi Super Adminni o'chirib bo'lmaydi.", show_alert=True)
    await edit(cb, f"🗑 {html.escape(await name_of(uid))} ({uid}) adminlikdan olib tashlansinmi?",
               kb([[B(text="✅ Ha", callback_data=f"adm:a:dd:{uid}"), B(text="❌ Yo'q", callback_data=f"adm:a:v:{uid}")]]))
    await cb.answer()


@router.callback_query(F.data.startswith("adm:a:dd:"))
async def delete(cb: CallbackQuery):
    uid = int(cb.data.split(":")[3])
    a = await repo.get_admin(uid)
    if (not a or uid in config.SUPER_ADMIN_IDS or uid == cb.from_user.id
            or (a["is_super"] and await repo.count_supers() <= 1)):
        return await cb.answer("O'chirib bo'lmaydi.", show_alert=True)
    await repo.remove_admin(uid)
    text, markup = await list_view()
    await edit(cb, text, markup)
    await cb.answer("🗑 O'chirildi")


@router.callback_query(F.data == "adm:a:add")
async def ask_add(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AddAdmin.waiting)
    await edit(cb, "➕ Yangi adminning <b>Telegram ID</b> raqamini yuboring (yoki uning biror xabarini forward qiling).",
               kb([[B(text="❌ Bekor qilish", callback_data="adm:adm")]]))
    await cb.answer()


@router.message(AddAdmin.waiting)
async def got_admin(message: Message, state: FSMContext):
    uid = None
    origin = message.forward_origin
    if origin is not None and getattr(origin, "type", "") == "user":
        uid = origin.sender_user.id
    elif message.text and message.text.strip().isdigit():
        uid = int(message.text.strip())
    if not uid:
        return await message.answer("❌ Tushunmadim. ID raqam yuboring yoki forward qiling.")
    if await repo.get_admin(uid):
        return await message.answer("Bu foydalanuvchi allaqachon admin.")
    await repo.add_admin(uid)
    await state.clear()
    text, markup = await admin_view(uid)
    await message.answer("✅ Admin qo'shildi. Endi huquqlarini belgilang.\n\n" + text, reply_markup=markup)
