import html
import logging
import secrets
import shutil
import time
import uuid

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, Message

import config
from database import repo
from handlers.media import ACTIVE, BITRATE, SEM, SESSIONS
from handlers.music import SEARCHES, Search, remember, render
from services.base import MediaError
from services.music_identification import find_similar, identify
from services.music_search import search_tracks
from services.waiting import Waiting

log = logging.getLogger(__name__)
router = Router()

TG_DOWNLOAD_LIMIT = 20 * 1024 * 1024  # Bot API getFile limiti
SHAZAM_FILTER = (F.audio | F.voice | F.video | F.video_note
                 | F.document.mime_type.startswith("audio/") | F.document.mime_type.startswith("video/"))


def new_search(uid: int, query: str, tracks, **kw):
    remember(tracks)
    token = secrets.token_urlsafe(6)
    s = Search(uid, query, tracks, time.time(), **kw)
    SEARCHES[token] = s
    return token, s


@router.message(SHAZAM_FILTER)
async def on_media(message: Message, bot: Bot):
    uid = message.from_user.id
    media = message.audio or message.voice or message.video or message.video_note or message.document
    if (media.file_size or 0) > TG_DOWNLOAD_LIMIT:
        return await message.answer("📦 Fayl 20 MB dan katta. Qo'shiq yangragan qisqaroq qismini yuboring.")
    if await repo.get_setting("music_enabled") == "0":
        return await message.answer("⏸ Musiqa aniqlash vaqtincha o'chirilgan.")

    await repo.add_search(uid, "shazam", "media")
    wait = await message.answer("🎙 Qo'shiq aniqlanmoqda...")
    workdir = config.TEMP_DIR / uuid.uuid4().hex
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        src = workdir / "input"
        await bot.download(media, destination=src)
        async with Waiting(bot, message.chat.id):
            async with SEM:
                found = await identify(src, workdir)
        if not found:
            return await wait.edit_text("😕 Qo'shiq aniqlanmadi. Musiqa aniqroq eshitiladigan, 10-15 soniyalik qism yuboring.")

        await show_found(wait, uid, found)
    except ModuleNotFoundError:
        await repo.log_error("shazam", "shazamio o'rnatilmagan")
        await wait.edit_text("⚠️ Musiqa aniqlash xizmati serverda o'rnatilmagan.")
    except Exception as e:
        log.exception("shazam xatosi")
        await repo.log_error("shazam", str(e))
        await wait.edit_text("⚠️ Aniqlash xizmati hozir ishlamayapti. Keyinroq urinib ko'ring.")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


async def show_found(wait: Message, uid: int, found) -> None:
    """Aniqlangan qo'shiq bo'yicha ko'pi bilan 10 ta natija ko'rsatadi."""
    await repo.add_search(uid, "music", f"{found.artist} {found.title}")
    header = f"🎙 <b>Aniqlandi:</b> {html.escape(found.title)} — {html.escape(found.artist)}"
    try:
        tracks = (await search_tracks(f"{found.artist} {found.title}", 10))[:10]
    except MediaError as e:
        await repo.log_error("music_search", e.detail)
        tracks = []
    if not tracks:
        return await wait.edit_text(header + "\n\nBu qo'shiq uchun yuklab olish natijalari topilmadi.")
    token, s = new_search(uid, found.title, tracks, header=header,
                          similar={"key": found.key, "title": found.title, "artist": found.artist})
    text, kb = render(token, s, 0)
    await wait.edit_text(text, reply_markup=kb)


@router.callback_query(F.data.startswith("song:"))
async def on_song(cb: CallbackQuery, bot: Bot):
    """Video ichidagi musiqani topadi (audioni ajratib bermaydi): aniqlaydi va 10 tagacha natija ko'rsatadi."""
    sess = SESSIONS.get(cb.data.split(":")[1])
    uid = cb.from_user.id
    if not sess:
        return await cb.answer("Eskirgan. Havolani qayta yuboring.", show_alert=True)
    if uid != sess.user_id:
        return await cb.answer()
    if await repo.get_setting("music_enabled") == "0":
        return await cb.answer("⏸ Musiqa aniqlash vaqtincha o'chirilgan.", show_alert=True)
    if uid in ACTIVE:
        return await cb.answer("⏳ Avvalgi yuklama tugashini kuting.", show_alert=True)
    ACTIVE.add(uid)
    await cb.answer()
    await repo.add_search(uid, "shazam", "video")
    wait = await cb.message.answer("🎙 Qo'shiq aniqlanmoqda...")
    workdir = config.TEMP_DIR / uuid.uuid4().hex
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        async with Waiting(bot, cb.message.chat.id):
            async with SEM:
                path = await sess.platform.download(sess.info, "a", "", 128, workdir, config.MAX_FILE_MB * 1024 * 1024)
                found = await identify(path, workdir)
        if not found:
            return await wait.edit_text("😕 Bu videodagi qo'shiq aniqlanmadi.")
        await show_found(wait, uid, found)
    except MediaError as e:
        await wait.edit_text(e.user_message)
    except ModuleNotFoundError:
        await repo.log_error("shazam", "shazamio o'rnatilmagan")
        await wait.edit_text("⚠️ Musiqa aniqlash xizmati serverda o'rnatilmagan.")
    except Exception as e:
        log.exception("video musiqasini aniqlash xatosi")
        await repo.log_error("shazam", str(e))
        await wait.edit_text("⚠️ Aniqlash xizmati hozir ishlamayapti. Keyinroq urinib ko'ring.")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        ACTIVE.discard(uid)


@router.callback_query(F.data.startswith("sim:"))
async def on_similar(cb: CallbackQuery):
    s = SEARCHES.get(cb.data.split(":")[1])
    if not s or not s.similar:
        return await cb.answer("Eskirgan. Qo'shiqni qayta aniqlang.", show_alert=True)
    if cb.from_user.id != s.user_id:
        return await cb.answer()
    await cb.answer()
    info = s.similar
    wait = await cb.message.answer("🎶 O'xshash musiqalar qidirilmoqda...")
    try:
        async with SEM:
            tracks, kind = await find_similar(info)
    except MediaError as e:
        await repo.log_error("music_search", e.detail)
        return await wait.edit_text(e.user_message)
    except Exception as e:
        log.exception("o'xshash qidiruv xatosi")
        await repo.log_error("music_search", str(e))
        return await wait.edit_text("⚠️ O'xshash musiqalarni topib bo'lmadi.")
    if not tracks:
        return await wait.edit_text("😕 O'xshash musiqalar topilmadi.")
    base = f"{html.escape(info['title'])} — {html.escape(info['artist'])}"
    header = (f"🎶 <b>O'xshash musiqalar</b> (Shazam tavsiyasi): {base}" if kind == "related"
              else f"🎶 Shazam tavsiyasi topilmadi, shu ijrochining boshqa qo'shiqlari: {base}")
    token, s2 = new_search(cb.from_user.id, info["title"], tracks, header=header)
    text, kb = render(token, s2, 0)
    await wait.edit_text(text, reply_markup=kb)
