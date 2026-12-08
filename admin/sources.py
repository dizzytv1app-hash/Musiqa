import html
import importlib.metadata
import importlib.util
import shutil
from pathlib import Path

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup

import config
from admin.filters import HasPerm
from database import repo
from utils.timeutils import to_local

router = Router()
router.callback_query.filter(HasPerm("sources"))

TITLE = {"youtube": "YouTube", "tiktok": "TikTok", "instagram": "Instagram",
         "facebook": "Facebook", "pinterest": "Pinterest"}


def services_status() -> list[str]:
    try:
        ytdlp = importlib.metadata.version("yt-dlp")
    except importlib.metadata.PackageNotFoundError:
        ytdlp = None
    cookies = bool(config.COOKIES_FILE) and Path(config.COOKIES_FILE).is_file()
    return [
        f"{'✅' if ytdlp else '❌'} yt-dlp: {ytdlp or 'o`rnatilmagan'}".replace("`", "'"),
        f"{'✅' if shutil.which('ffmpeg') else '❌'} ffmpeg",
        f"{'✅' if cookies else '➖'} cookies.txt: {'bor' if cookies else 'yo`q (ixtiyoriy)'}".replace("`", "'"),
    ]


async def render():
    rows = await repo.platforms_status()
    lines = ["🌐 <b>Media manbalari</b>\n"]
    kb, row = [], []
    for r in rows:
        title = TITLE.get(r["name"], r["name"])
        ok = to_local(r["last_ok"]) if r["last_ok"] else "—"
        err = to_local(r["last_error_at"]) if r["last_error_at"] else "—"
        lines.append(f"{'✅' if r['enabled'] else '⛔'} <b>{title}</b>\n   oxirgi muvaffaqiyat: {ok}\n   oxirgi xato: {err}")
        row.append(B(text=f"{'🔕 O`chirish' if r['enabled'] else '🔔 Yoqish'}: {title}".replace("`", "'"),
                     callback_data=f"adm:src:t:{r['name']}"))
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    lines.append("\n🔧 <b>Xizmatlar holati:</b>")
    lines += services_status()
    kb.append([B(text="🧾 Xatolar", callback_data="adm:src:err"), B(text="🔄 Yangilash", callback_data="adm:src")])
    kb.append([B(text="⬅️ Orqaga", callback_data="adm:home")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb)


async def show(cb: CallbackQuery):
    text, kb = await render()
    try:
        await cb.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        pass


@router.callback_query(F.data == "adm:src")
async def open_sources(cb: CallbackQuery):
    await show(cb)
    await cb.answer()


@router.callback_query(F.data.startswith("adm:src:t:"))
async def toggle(cb: CallbackQuery):
    await repo.toggle_platform(cb.data.split(":")[3])
    await show(cb)
    await cb.answer("Saqlandi")


@router.callback_query(F.data == "adm:src:err")
async def errors(cb: CallbackQuery):
    rows = await repo.recent_errors(list(TITLE), 15)
    lines = ["🧾 <b>Oxirgi xatolar</b>\n"] + [
        f"{to_local(r['created_at'])} · <b>{r['source']}</b>\n{html.escape(r['message'][:160])}" for r in rows
    ] if rows else ["🧾 Xatolar yo'q."]
    kb = InlineKeyboardMarkup(inline_keyboard=[[B(text="⬅️ Orqaga", callback_data="adm:src")]])
    try:
        await cb.message.edit_text("\n".join(lines), reply_markup=kb)
    except TelegramBadRequest:
        pass
    await cb.answer()
