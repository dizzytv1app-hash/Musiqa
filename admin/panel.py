from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (CallbackQuery, KeyboardButton, Message, ReplyKeyboardMarkup,
                           ReplyKeyboardRemove)

from admin.filters import HasPerm
from database import repo

router = Router()
router.message.filter(HasPerm())
router.callback_query.filter(HasPerm())

TEXT = "🛠 <b>Admin panel</b>\n\nBo'limni pastdagi tugmalardan tanlang."
CLOSE = "✖️ Yopish"
WAIT_BTN = "⏳ Qum soat"

# (huquq, tugma matni, bo'lim). Yangi bo'limlar shu ro'yxatga qo'shiladi.
MENU = [
    ("stats", "📊 Statistika", "stats"),
    ("users", "👥 Foydalanuvchilar", "users"),
    ("broadcast", "📣 Xabar yuborish", "bc"),
    ("sources", "🌐 Media manbalari", "src"),
    ("music", "🎵 Musiqa tizimi", "mus"),
    ("subs", "📢 Majburiy obuna", "subs"),
    ("super", "👑 Adminlar", "adm"),
    ("settings", "⚙️ Bot sozlamalari", "set"),
]
LABELS = {text: section for _, text, section in MENU}


class _Cb:
    """Pastdagi klaviatura tugmasi bosilganda mavjud inline bo'limlarni qayta ishlatish uchun
    (cb.message — bo'limga aylanadigan xabar)."""

    def __init__(self, message: Message, user):
        self.message, self.from_user, self.data = message, user, ""

    async def answer(self, *a, **k):
        return True


async def menu_kb(user_id: int) -> ReplyKeyboardMarkup:
    btns = [KeyboardButton(text=text) for perm, text, _ in MENU if await repo.has_perm(user_id, perm)]
    if await repo.has_perm(user_id, "settings"):
        btns.append(KeyboardButton(text=WAIT_BTN))
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    rows.append([KeyboardButton(text=CLOSE)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(TEXT, reply_markup=await menu_kb(message.from_user.id))


@router.message(F.text == CLOSE)
async def close(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Admin klaviaturasi yopildi. Qayta ochish: /admin", reply_markup=ReplyKeyboardRemove())


@router.message(F.text.in_(set(LABELS)))
async def section(message: Message, state: FSMContext):
    sec = LABELS[message.text]
    perm = next(p for p, _, s in MENU if s == sec)
    if not await repo.has_perm(message.from_user.id, perm):
        return
    await state.clear()
    # import bu yerda: aylana importlarni oldini oladi
    from admin import (admins, broadcast, music, settings, sources, statistics,
                       subscriptions, users)
    entry = {"stats": statistics.show, "users": users.menu, "bc": broadcast.menu, "src": sources.open_sources,
             "mus": music.open_music, "subs": subscriptions.open_menu, "adm": admins.open_admins,
             "set": settings.open_settings}[sec]
    holder = await message.answer("⏳")
    cb = _Cb(holder, message.from_user)
    if sec in ("users", "bc", "subs", "adm", "set"):
        await entry(cb, state)
    else:
        await entry(cb)


@router.callback_query(F.data == "adm:home")
async def home(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await cb.message.edit_text(TEXT)
    except TelegramBadRequest:
        pass
    await cb.answer()
