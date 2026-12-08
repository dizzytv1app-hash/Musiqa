import html
import importlib.util

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup

from admin.filters import HasPerm
from database import repo
from utils.timeutils import to_local

router = Router()
router.callback_query.filter(HasPerm("music"))
MUSIC_SOURCES = ["music_search", "shazam", "audio_processing"]


async def edit(cb: CallbackQuery, text: str, kb: InlineKeyboardMarkup):
    try:
        await cb.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        pass


async def show(cb: CallbackQuery):
    on = await repo.get_setting("music_enabled") != "0"
    shazam_ok = importlib.util.find_spec("shazamio") is not None
    last_err = await repo.recent_errors(["shazam"], 1)
    text = (
        "🎵 <b>Musiqa tizimi</b>\n\n"
        f"Qidiruv va aniqlash: {'✅ yoqilgan' if on else '⛔ o`chirilgan'}\n"
        f"Shazam (shazamio): {'✅ o`rnatilgan' if shazam_ok else '❌ o`rnatilmagan'}\n"
        f"Shazam oxirgi xatosi: {to_local(last_err[0]['created_at']) if last_err else 'yo`q'}\n\n"
        f"🔎 Musiqa qidiruvlari: jami {await repo.count_searches('music')}, "
        f"bugun {await repo.count_searches('music', True)}\n"
        f"🎙 Shazam so'rovlari: jami {await repo.count_searches('shazam')}, "
        f"bugun {await repo.count_searches('shazam', True)}"
    ).replace("`", "'")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [B(text="🔕 O'chirish" if on else "🔔 Yoqish", callback_data="adm:mus:t")],
        [B(text="📈 Eng ko'p qidirilganlar", callback_data="adm:mus:top"),
         B(text="⚠️ API xatolari", callback_data="adm:mus:err")],
        [B(text="⬅️ Orqaga", callback_data="adm:home")],
    ])
    await edit(cb, text, kb)


@router.callback_query(F.data == "adm:mus")
async def open_music(cb: CallbackQuery):
    await show(cb)
    await cb.answer()


@router.callback_query(F.data == "adm:mus:t")
async def toggle(cb: CallbackQuery):
    on = await repo.get_setting("music_enabled") != "0"
    await repo.set_setting("music_enabled", "0" if on else "1")
    await show(cb)
    await cb.answer("Saqlandi")


def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[B(text="⬅️ Orqaga", callback_data="adm:mus")]])


@router.callback_query(F.data == "adm:mus:top")
async def top(cb: CallbackQuery):
    rows = await repo.top_music(10)
    lines = ["📈 <b>Eng ko'p qidirilgan qo'shiqlar</b>\n"] + [
        f"{i}. {html.escape(r['q'])[:50]} — {r['n']} marta" for i, r in enumerate(rows, 1)
    ] if rows else ["📈 Hali qidiruv yo'q."]
    await edit(cb, "\n".join(lines), back_kb())
    await cb.answer()


@router.callback_query(F.data == "adm:mus:err")
async def errors(cb: CallbackQuery):
    rows = await repo.recent_errors(MUSIC_SOURCES, 12)
    lines = ["⚠️ <b>Musiqa tizimi xatolari</b>\n"] + [
        f"{to_local(r['created_at'])} · <b>{r['source']}</b>\n{html.escape(r['message'][:160])}" for r in rows
    ] if rows else ["⚠️ Xatolar yo'q."]
    await edit(cb, "\n".join(lines), back_kb())
    await cb.answer()
