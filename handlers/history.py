import html
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from database import repo
from keyboards.inline import pager_kb
from utils.timeutils import to_local

router = Router()
PAGE = 10
ICON = {"link": "🔗", "music": "🎵", "shazam": "🎙", "video": "🎬", "image": "🖼", "audio": "🎧"}
STATUS = {"success": "✅", "failed": "❌", "pending": "⏳", "": ""}


async def render(user_id: int, page: int):
    total = await repo.history_count(user_id)
    if not total:
        return "📜 Tarix hozircha bo'sh.", None
    pages = (total + PAGE - 1) // PAGE
    page = max(0, min(page, pages - 1))
    rows = await repo.history_page(user_id, PAGE, page * PAGE)
    lines = [f"📜 <b>Tarix</b> ({page + 1}/{pages})\n"]
    for r in rows:
        text = html.escape(r["text"])[:60]
        lines.append(f"{ICON.get(r['type'], '•')} {text} {STATUS.get(r['status'], '')}\n"
                     f"<i>{to_local(r['created_at'])}</i>")
    return "\n".join(lines), pager_kb("hist", page, pages)


@router.message(Command("history"))
async def cmd_history(message: Message):
    text, kb = await render(message.from_user.id, 0)
    await message.answer(text, reply_markup=kb, disable_web_page_preview=True)


@router.callback_query(F.data.startswith("hist:"))
async def page(cb: CallbackQuery):
    text, kb = await render(cb.from_user.id, int(cb.data.split(":")[1]))
    try:
        await cb.message.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    except TelegramBadRequest:
        pass
    await cb.answer()
