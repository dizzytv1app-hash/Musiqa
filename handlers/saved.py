import html
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup, Message
from database import repo
from keyboards.inline import pager_row

router = Router()
PAGE = 10
ICON = {"video": "🎬", "image": "🖼", "audio": "🎧", "music": "🎵"}


async def render(user_id: int, page: int):
    total = await repo.saved_count(user_id)
    if not total:
        return "💾 Saqlanganlar bo'sh.", None
    pages = (total + PAGE - 1) // PAGE
    page = max(0, min(page, pages - 1))
    rows = await repo.saved_page(user_id, PAGE, page * PAGE)
    kb = [[B(text=f"{ICON.get(r['media_type'], '📎')} {r['title'][:45]}", callback_data=f"sv:view:{r['id']}")]
          for r in rows]
    if pages > 1:
        kb.append(pager_row("sv:list", page, pages))
    return f"💾 <b>Saqlanganlar</b> ({total})", InlineKeyboardMarkup(inline_keyboard=kb)


@router.message(Command("saved"))
async def cmd_saved(message: Message):
    text, kb = await render(message.from_user.id, 0)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("sv:list:"))
async def list_page(cb: CallbackQuery):
    text, kb = await render(cb.from_user.id, int(cb.data.split(":")[2]))
    try:
        await cb.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        pass
    await cb.answer()


@router.callback_query(F.data.startswith("sv:view:"))
async def view(cb: CallbackQuery):
    item = await repo.get_saved(cb.from_user.id, int(cb.data.split(":")[2]))
    if not item:
        return await cb.answer("Topilmadi", show_alert=True)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [B(text="🔗 Havolani ochish", url=item["url"])],
        [B(text="🗑 O'chirish", callback_data=f"sv:del:{item['id']}"),
         B(text="⬅️ Orqaga", callback_data="sv:list:0")],
    ])
    await cb.message.edit_text(
        f"{ICON.get(item['media_type'], '📎')} <b>{html.escape(item['title'])}</b>\n{html.escape(item['url'])}",
        reply_markup=kb, disable_web_page_preview=True)
    await cb.answer()


@router.callback_query(F.data.startswith("sv:del:"))
async def delete(cb: CallbackQuery):
    await repo.delete_saved(cb.from_user.id, int(cb.data.split(":")[2]))
    text, kb = await render(cb.from_user.id, 0)
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer("🗑 O'chirildi")
