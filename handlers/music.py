import html
import logging
import secrets
import shutil
import time
import uuid
from dataclasses import dataclass

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton as B, InlineKeyboardMarkup, Message

import config
from database import repo
from handlers.media import ACTIVE, BITRATE, SEM
from keyboards.inline import pager_row
from services.base import MediaError
from services.music_search import Track, download_audio, fmt_duration, search_tracks
from services.waiting import Waiting

log = logging.getLogger(__name__)
router = Router()

PAGE, TTL, TRACKS_CAP = 10, 3600, 5000
MAX_RESULTS = 10   # qidiruv natijasi hech qachon 10 tadan oshmaydi


@dataclass
class Search:
    user_id: int
    query: str
    tracks: list[Track]
    created: float
    header: str = ""
    similar: dict | None = None   # Shazam natijasi: {"key","title","artist"}


SEARCHES: dict[str, Search] = {}
TRACKS: dict[str, Track] = {}   # video id -> Track (saqlash/versiyalar/o'xshashlar uchun)


def remember(tracks: list[Track]) -> None:
    for t in tracks:
        TRACKS[t.id] = t
    while len(TRACKS) > TRACKS_CAP:
        TRACKS.pop(next(iter(TRACKS)))


def track_line(t: Track) -> str:
    artist = f" — {html.escape(t.artist)}" if t.artist else ""
    return f"{html.escape(t.title)}{artist} — {fmt_duration(t.duration)} ({t.version})"


def render(token: str, s: Search, page: int):
    total = len(s.tracks)
    pages = (total + PAGE - 1) // PAGE
    page = max(0, min(page, pages - 1))
    start = page * PAGE
    chunk = s.tracks[start:start + PAGE]
    if s.header:
        lines = [s.header, f"\n📋 Natijalar ({start + 1}-{start + len(chunk)} / {total}):\n"]
    else:
        lines = [f"🎵 <b>{html.escape(s.query)}</b> bo'yicha natijalar ({start + 1}-{start + len(chunk)} / {total}):\n"]
    lines += [f"{i}. {track_line(t)}" for i, t in enumerate(chunk, start + 1)]
    lines.append("\nKerakli raqamni bosing, qo'shiq MP3 holida yuboriladi.")
    nums = [B(text=str(i), callback_data=f"ms:{token}:{i - 1}") for i in range(start + 1, start + len(chunk) + 1)]
    rows = [nums[i:i + 5] for i in range(0, len(nums), 5)]
    if pages > 1:
        rows.append(pager_row(f"mp:{token}", page, pages))
    if s.similar:
        rows.append([B(text="🎶 O'xshash musiqalar", callback_data=f"sim:{token}")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


def track_kb(t: Track) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text="🔗 Ochish", url=t.url), B(text="💾 Saqlash", callback_data=f"msave:{t.id}")],
        [B(text="🎚 Versiyalar", callback_data=f"vm:{t.id}")],
    ])


@router.message(F.text & ~F.text.startswith("/"))
async def on_text(message: Message, bot: Bot):
    uid = message.from_user.id
    q = " ".join(message.text.split())
    if len(q) > 100:
        return await message.answer("✂️ Qisqaroq yozing (100 belgigacha).")
    if await repo.get_setting("music_enabled") == "0":
        return await message.answer("⏸ Musiqa qidiruvi vaqtincha o'chirilgan.")

    await repo.add_search(uid, "music", q)
    wait = await message.answer("🔎 Qidirilmoqda...")
    try:
        async with Waiting(bot, message.chat.id):
            tracks = await search_tracks(q, MAX_RESULTS)
        tracks = tracks[:MAX_RESULTS]
    except MediaError as e:
        await repo.log_error("music_search", e.detail)
        return await wait.edit_text(e.user_message)
    except Exception as e:
        log.exception("music qidiruv xatosi")
        await repo.log_error("music_search", str(e))
        return await wait.edit_text("⚠️ Qidiruvda xatolik. Keyinroq urinib ko'ring.")
    if not tracks:
        return await wait.edit_text("😕 Hech narsa topilmadi. Nomini boshqacha yozib ko'ring.")

    remember(tracks)
    now = time.time()
    for k in [k for k, v in SEARCHES.items() if now - v.created > TTL]:
        SEARCHES.pop(k, None)
    token = secrets.token_urlsafe(6)
    s = Search(uid, q, tracks, now)
    SEARCHES[token] = s
    text, kb = render(token, s, 0)
    await wait.edit_text(text, reply_markup=kb)


@router.callback_query(F.data.startswith("mp:"))
async def on_page(cb: CallbackQuery):
    _, token, page = cb.data.split(":")
    s = SEARCHES.get(token)
    if not s:
        return await cb.answer("Eskirgan. Qayta qidiring.", show_alert=True)
    text, kb = render(token, s, int(page))
    try:
        await cb.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass
    await cb.answer()


@router.callback_query(F.data.startswith("ms:"))
async def on_pick(cb: CallbackQuery, bot: Bot):
    _, token, idx = cb.data.split(":")
    s, uid = SEARCHES.get(token), cb.from_user.id
    if not s:
        return await cb.answer("Eskirgan. Qayta qidiring.", show_alert=True)
    if uid != s.user_id:
        return await cb.answer()
    if uid in ACTIVE:
        return await cb.answer("⏳ Avvalgi yuklama tugashini kuting.", show_alert=True)
    t = s.tracks[int(idx)]
    row = await repo.get_user(uid)
    bitrate = BITRATE.get(row["audio_quality"], 320)
    ck = f"m:{t.id}:{bitrate}"
    cached = await repo.cache_get(ck)
    if cached:  # avval yuborilgan qo'shiq: bir zumda
        await cb.answer()
        me = await bot.me()
        try:
            await bot.send_audio(cb.message.chat.id, cached["file_id"], caption=f"🤖 @{me.username}",
                                 reply_markup=track_kb(t))
            await repo.add_download(uid, "music", t.url, "audio", t.title)
            return
        except TelegramBadRequest:
            await repo.cache_drop(ck)

    ACTIVE.add(uid)
    await cb.answer()
    status = await cb.message.answer(f"⏳ Yuklanmoqda: {html.escape(t.title)[:60]}")
    dl_id = await repo.add_download(uid, "music", t.url, "audio", t.title)
    workdir = config.TEMP_DIR / uuid.uuid4().hex
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        async with Waiting(bot, cb.message.chat.id):
            async with SEM:
                path = await download_audio(t, bitrate, workdir, config.MAX_FILE_MB * 1024 * 1024)
            me = await bot.me()
            sent = await bot.send_audio(cb.message.chat.id, FSInputFile(path), title=t.title[:64],
                                        performer=t.artist[:64] or None, duration=t.duration,
                                        caption=f"🤖 @{me.username}", reply_markup=track_kb(t))
        if sent.audio:
            await repo.cache_put(ck, sent.audio.file_id, t.title, t.duration)
        await repo.finish_download(dl_id, True)
    except MediaError as e:
        await repo.finish_download(dl_id, False, e.detail)
        await repo.log_error("music_search", e.detail)
        await cb.message.answer(e.user_message)
    except Exception as e:
        log.exception("musiqa yuborish xatosi")
        await repo.finish_download(dl_id, False, str(e))
        await repo.log_error("music_search", str(e))
        await cb.message.answer("⚠️ Qo'shiqni yuborib bo'lmadi. Boshqasini sinab ko'ring.")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        ACTIVE.discard(uid)
        try:
            await status.delete()
        except Exception:
            pass


@router.callback_query(F.data.startswith("msave:"))
async def on_save(cb: CallbackQuery):
    t = TRACKS.get(cb.data.split(":")[1])
    if not t:
        return await cb.answer("Eskirgan. Qayta qidiring.", show_alert=True)
    title = f"{t.title} — {t.artist}" if t.artist else t.title
    added = await repo.add_saved(cb.from_user.id, title, t.url, "music")
    await cb.answer("💾 Saqlandi" if added else "Allaqachon saqlangan")
