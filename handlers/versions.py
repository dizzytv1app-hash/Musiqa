import html
import logging
import secrets
import shutil
import time
import uuid

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton as B, InlineKeyboardMarkup

import config
from database import repo
from handlers.media import ACTIVE, BITRATE, SEM
from handlers.music import SEARCHES, TRACKS, Search, remember, render, track_kb
from services.audio_processing import PROCESSED, process
from services.base import MediaError
from services.music_search import SEARCH_VERSIONS, clean_title, download_audio, find_version

log = logging.getLogger(__name__)
router = Router()

MENU_TEXT = "🎚 <b>Versiyani tanlang</b>\n🎛 — shu qo'shiqdan avtomatik yasaladi\n🔎 — YouTube'dan qidiriladi (topilmasa, topilmadi deyiladi)"


def menu_kb(vid: str) -> InlineKeyboardMarkup:
    def b(icon, code, label):
        return B(text=f"{icon} {label}", callback_data=f"vr:{vid}:{code}")
    return InlineKeyboardMarkup(inline_keyboard=[
        [b("🎛", "sl", "Slowed"), b("🎛", "su", "Speed Up")],
        [b("🎛", "rv", "Reverb"), b("🎛", "sr", "Slowed + Reverb")],
        [b("🎛", "nc", "Nightcore"), b("🎛", "bb", "Bass Boost")],
        [b("🔎", "rm", "Remix"), b("🔎", "in", "Instrumental")],
        [b("🔎", "ka", "Karaoke")],
        [B(text="⬅️ Orqaga", callback_data=f"vb:{vid}")],
    ])


@router.callback_query(F.data.startswith("vm:"))
async def open_menu(cb: CallbackQuery):
    vid = cb.data.split(":")[1]
    if vid not in TRACKS:
        return await cb.answer("Eskirgan. Qayta qidiring.", show_alert=True)
    await cb.message.edit_caption(caption=MENU_TEXT, reply_markup=menu_kb(vid))
    await cb.answer()


@router.callback_query(F.data.startswith("vb:"))
async def back(cb: CallbackQuery, bot: Bot):
    t = TRACKS.get(cb.data.split(":")[1])
    if not t:
        return await cb.answer("Eskirgan. Qayta qidiring.", show_alert=True)
    me = await bot.me()
    await cb.message.edit_caption(caption=f"🤖 @{me.username}", reply_markup=track_kb(t))
    await cb.answer()


@router.callback_query(F.data.startswith("vr:"))
async def on_version(cb: CallbackQuery, bot: Bot):
    _, vid, code = cb.data.split(":")
    t, uid = TRACKS.get(vid), cb.from_user.id
    if not t:
        return await cb.answer("Eskirgan. Qayta qidiring.", show_alert=True)
    if uid in ACTIVE:
        return await cb.answer("⏳ Avvalgi yuklama tugashini kuting.", show_alert=True)
    if code in SEARCH_VERSIONS:
        return await search_version(cb, t, code)
    if code not in PROCESSED:
        return await cb.answer()

    label = PROCESSED[code][0]
    ACTIVE.add(uid)
    await cb.answer()
    status = await cb.message.answer(f"🎛 {label} tayyorlanmoqda, kuting...")
    dl_id = await repo.add_download(uid, "music", t.url, "audio", f"{t.title} ({label})")
    workdir = config.TEMP_DIR / uuid.uuid4().hex
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        row = await repo.get_user(uid)
        limit = config.MAX_FILE_MB * 1024 * 1024
        async with SEM:
            src = await download_audio(t, 320, workdir, limit)
            out = await process(src, code, BITRATE.get(row["audio_quality"], 320), workdir)
        if out.stat().st_size > limit:
            raise MediaError("📦 Natija Telegram limitidan katta. Sozlamalarda audio sifatini pasaytiring.",
                             "processed too large", "toolarge")
        me = await bot.me()
        await bot.send_audio(cb.message.chat.id, FSInputFile(out), title=f"{t.title} ({label})"[:64],
                             performer=t.artist[:64] or None, caption=f"🎛 {label}\n🤖 @{me.username}",
                             reply_markup=track_kb(t))
        await repo.finish_download(dl_id, True)
    except MediaError as e:
        await repo.finish_download(dl_id, False, e.detail)
        await repo.log_error("audio_processing", e.detail)
        await cb.message.answer(e.user_message)
    except Exception as e:
        log.exception("versiya yaratish xatosi")
        await repo.finish_download(dl_id, False, str(e))
        await repo.log_error("audio_processing", str(e))
        await cb.message.answer("⚠️ Versiyani yaratib bo'lmadi.")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        ACTIVE.discard(uid)
        try:
            await status.delete()
        except Exception:
            pass


async def search_version(cb: CallbackQuery, t, code: str):
    label, keyword = SEARCH_VERSIONS[code]
    uid = cb.from_user.id
    await cb.answer()
    wait = await cb.message.answer(f"🔎 {label} versiyasi qidirilmoqda...")
    try:
        tracks = await find_version(t, keyword)
    except MediaError as e:
        await repo.log_error("music_search", e.detail)
        return await wait.edit_text(e.user_message)
    except Exception as e:
        log.exception("versiya qidiruvi xatosi")
        await repo.log_error("music_search", str(e))
        return await wait.edit_text("⚠️ Qidiruvda xatolik. Keyinroq urinib ko'ring.")
    if not tracks:
        return await wait.edit_text(f"😕 «{html.escape(clean_title(t.title))}» uchun {label} versiyasi topilmadi.")
    remember(tracks)
    token = secrets.token_urlsafe(6)
    s = Search(uid, f"{clean_title(t.title)} — {label}", tracks, time.time())
    SEARCHES[token] = s
    text, kb = render(token, s, 0)
    await wait.edit_text(text, reply_markup=kb)
