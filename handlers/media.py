import asyncio
import html
import logging
import re
import secrets
import shutil
import time
import uuid
from dataclasses import dataclass

from urllib.parse import urlsplit

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton as B, InlineKeyboardMarkup, Message

import config
from database import repo
from services.base import MediaError, MediaInfo, Platform
from services.registry import PLATFORMS, detect
from services.waiting import Waiting

log = logging.getLogger(__name__)
router = Router()

URL_RE = re.compile(r"https?://[^\s<>\"']+")
BITRATE = {"high": 320, "medium": 192, "low": 128}
TTL = 3600


@dataclass
class Session:
    user_id: int
    url: str
    platform: Platform
    info: MediaInfo
    created: float


SESSIONS: dict[str, Session] = {}
ACTIVE: set[int] = set()
SEM = asyncio.Semaphore(config.MAX_CONCURRENT_DOWNLOADS)

# Shu manbalarda havola yuborilsa, video darrov yuboriladi (sifat so'ralmaydi). YouTube eskicha qoladi.
DIRECT = {"instagram", "tiktok", "facebook", "pinterest"}


def norm_url(platform: Platform, url: str) -> str:
    """Kesh kaliti uchun: tracking parametrlarsiz havola (Facebook'da so'rov qismi muhim)."""
    if platform.name == "facebook":
        return url.split("#")[0]
    p = urlsplit(url)
    return f"{p.netloc.lower()}{p.path.rstrip('/')}"


def new_session(uid: int, url: str, platform: Platform, info: MediaInfo) -> str:
    now = time.time()
    for k in [k for k, s in SESSIONS.items() if now - s.created > TTL]:
        SESSIONS.pop(k, None)
    token = secrets.token_urlsafe(6)
    SESSIONS[token] = Session(uid, url, platform, info, now)
    return token


def direct_kb(token: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text="💾 Saqlash", callback_data=f"save:{token}")],
        [B(text="🎵 Qo'shiqni yuklab olish", callback_data=f"song:{token}")],
    ])


async def send_direct(message: Message, bot: Bot, platform: Platform, url: str) -> bool:
    """Videoni darrov yuboradi. True — javob berildi; False — video emas (rasm va h.k.), eski karta ko'rsatiladi."""
    uid, chat = message.from_user.id, message.chat.id
    key = f"v:{platform.name}:{norm_url(platform, url)}"
    me = await bot.me()
    caption = f"📥 @{me.username} orqali yuklab olindi"

    cached = await repo.cache_get(key)
    if cached:  # avval yuborilgan: qayta yuklamasdan bir zumda yuboramiz
        try:
            info = MediaInfo(platform.name, url, cached["title"] or "Video", duration=cached["duration"], has_audio=True)
            token = new_session(uid, url, platform, info)
            await bot.send_video(chat, cached["file_id"], caption=caption, reply_markup=direct_kb(token))
            await repo.add_download(uid, platform.name, url, "video", info.title)
            return True
        except TelegramBadRequest:
            await repo.cache_drop(key)

    if uid in ACTIVE:
        await message.answer("⏳ Avvalgi yuklama tugashini kuting.")
        return True
    ACTIVE.add(uid)
    status = await message.answer("⏳ Yuklanmoqda, kuting...")
    dl_id = await repo.add_download(uid, platform.name, url, "video")
    workdir = config.TEMP_DIR / uuid.uuid4().hex
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        async with Waiting(bot, chat):
            async with SEM:
                path, raw = await platform.download_direct(url, workdir, config.MAX_FILE_MB * 1024 * 1024)
            title = (raw.get("title") or "Video")[:200]
            dur = int(raw["duration"]) if raw.get("duration") else None
            info = MediaInfo(platform.name, url, title, uploader=raw.get("uploader") or "", duration=dur, has_audio=True)
            token = new_session(uid, url, platform, info)
            sent = await bot.send_video(chat, FSInputFile(path), caption=caption, duration=dur,
                                        width=raw.get("width"), height=raw.get("height"),
                                        supports_streaming=True, reply_markup=direct_kb(token))
        if sent.video:
            await repo.cache_put(key, sent.video.file_id, title, dur)
        await repo.finish_download(dl_id, True)
        await repo.platform_ok(platform.name)
        return True
    except MediaError as e:
        if e.kind == "nomedia":
            await repo.finish_download(dl_id, False, e.detail)
            return False
        await repo.finish_download(dl_id, False, e.detail)
        if e.kind == "generic":
            await repo.platform_error(platform.name, e.detail)
        await message.answer(e.user_message)
        return True
    except Exception as e:
        log.exception("direct yuborish xatosi")
        await repo.finish_download(dl_id, False, str(e))
        await repo.platform_error(platform.name, str(e))
        await message.answer("⚠️ Videoni yuborib bo'lmadi. Keyinroq urinib ko'ring.")
        return True
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        ACTIVE.discard(uid)
        try:
            await status.delete()
        except Exception:
            pass


def fmt_duration(sec: int | None) -> str:
    if not sec:
        return ""
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def build_text(p: Platform, info: MediaInfo) -> str:
    lines = [f"<b>{html.escape(info.title)}</b>"]
    if info.uploader:
        lines.append(f"👤 {html.escape(info.uploader)}")
    if info.duration:
        lines.append(f"⏱ {fmt_duration(info.duration)}")
    lines.append(f"🌐 {p.title}")
    if info.album_count > 1:
        lines.append(f"📚 Postda {info.album_count} ta element bor, birinchisi yuklanadi.")
    if info.skipped_large:
        lines.append(f"⚠️ {config.MAX_FILE_MB} MB dan katta sifatlar Telegram limiti sabab ko'rsatilmadi.")
    lines.append("\nFormatni tanlang:")
    return "\n".join(lines)


def build_kb(token: str, info: MediaInfo) -> InlineKeyboardMarkup:
    rows, row = [], []
    for key, size in info.video_options:
        label = "Video" if key == "best" else f"{key}p"
        if size:
            label += f" · ~{size / 1048576:.0f} MB"
        row.append(B(text=f"🎬 {label}", callback_data=f"dl:{token}:v:{key}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    if info.has_audio:
        rows.append([B(text="🎧 Audio (MP3)", callback_data=f"dl:{token}:a")])
    if info.image_url:
        res = f" ({info.image_res})" if info.image_res else ""
        rows.append([B(text=f"🖼 Rasm{res}", callback_data=f"dl:{token}:i")])
    rows.append([B(text="💾 Saqlash", callback_data=f"save:{token}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(F.text.regexp(URL_RE))
async def on_link(message: Message, bot: Bot):
    uid = message.from_user.id
    url = URL_RE.search(message.text).group(0).rstrip(".,)")
    await repo.add_search(uid, "link", url)

    platform = detect(url)
    if not platform:
        names = ", ".join(p.title for p in PLATFORMS)
        return await message.answer(f"❌ Bu havola qo'llab-quvvatlanmaydi.\nQo'llab-quvvatlanadi: {names}.")
    if not await repo.platform_enabled(platform.name):
        return await message.answer(f"⏸ {platform.title} vaqtincha o'chirilgan.")

    if platform.name in DIRECT and await send_direct(message, bot, platform, url):
        return

    wait = await message.answer("⏳ Ma'lumot olinmoqda...")
    try:
        info = await platform.get_info(url)
    except MediaError as e:
        dl = await repo.add_download(uid, platform.name, url, "video")
        await repo.finish_download(dl, False, e.detail)
        if e.kind == "generic":
            await repo.platform_error(platform.name, e.detail)
        return await wait.edit_text(e.user_message)
    except Exception:
        log.exception("on_link kutilmagan xato")
        return await wait.edit_text("⚠️ Kutilmagan xatolik. Keyinroq urinib ko'ring.")

    token = new_session(uid, url, platform, info)

    text, kb = build_text(platform, info), build_kb(token, info)
    await wait.delete()
    if info.thumbnail:
        try:
            return await message.answer_photo(info.thumbnail, caption=text, reply_markup=kb)
        except Exception:
            pass
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("save:"))
async def on_save(cb: CallbackQuery):
    s = SESSIONS.get(cb.data.split(":")[1])
    if not s:
        return await cb.answer("Eskirgan. Havolani qayta yuboring.", show_alert=True)
    mtype = "image" if (s.info.image_url and not s.info.video_options and not s.info.has_audio) else "video"
    added = await repo.add_saved(cb.from_user.id, s.info.title, s.url, mtype)
    await cb.answer("💾 Saqlandi" if added else "Allaqachon saqlangan")


@router.callback_query(F.data.startswith("dl:"))
async def on_download(cb: CallbackQuery, bot: Bot):
    parts = cb.data.split(":")
    token, kind, key = parts[1], parts[2], (parts[3] if len(parts) > 3 else "")
    s = SESSIONS.get(token)
    uid = cb.from_user.id
    if not s:
        return await cb.answer("Eskirgan. Havolani qayta yuboring.", show_alert=True)
    if uid != s.user_id:
        return await cb.answer()
    if uid in ACTIVE:
        return await cb.answer("⏳ Avvalgi yuklama tugashini kuting.", show_alert=True)
    if not await repo.platform_enabled(s.platform.name):
        return await cb.answer(f"{s.platform.title} vaqtincha o'chirilgan.", show_alert=True)

    row = await repo.get_user(uid)
    bitrate = BITRATE.get(row["audio_quality"], 320)
    ck = f"{kind}:{s.platform.name}:{norm_url(s.platform, s.url)}:{key}:{bitrate if kind == 'a' else ''}"
    if kind in ("v", "a"):
        cached = await repo.cache_get(ck)
        if cached:
            await cb.answer()
            me = await bot.me()
            cap = f"{html.escape(s.info.title)[:900]}\n\n🤖 @{me.username}"
            try:
                if kind == "v":
                    await bot.send_video(cb.message.chat.id, cached["file_id"], caption=cap)
                else:
                    await bot.send_audio(cb.message.chat.id, cached["file_id"], caption=cap)
                await repo.add_download(uid, s.platform.name, s.url, {"v": "video", "a": "audio"}[kind], s.info.title)
                return
            except TelegramBadRequest:
                await repo.cache_drop(ck)

    ACTIVE.add(uid)
    await cb.answer()
    status = await cb.message.answer("⏳ Yuklanmoqda, kuting...")
    media_type = {"v": "video", "a": "audio", "i": "image"}[kind]
    dl_id = await repo.add_download(uid, s.platform.name, s.url, media_type, s.info.title)
    workdir = config.TEMP_DIR / uuid.uuid4().hex
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        async with Waiting(bot, cb.message.chat.id):
            async with SEM:
                path = await s.platform.download(
                    s.info, kind, key, bitrate, workdir, config.MAX_FILE_MB * 1024 * 1024)
            await status.edit_text("📤 Yuborilmoqda...")
            me = await bot.me()
            caption = f"{html.escape(s.info.title)[:900]}\n\n🤖 @{me.username}"
            file = FSInputFile(path)
            chat = cb.message.chat.id
            sent = None
            if kind == "v":
                sent = await bot.send_video(chat, file, caption=caption, duration=s.info.duration, supports_streaming=True)
            elif kind == "a":
                sent = await bot.send_audio(chat, file, caption=caption, title=s.info.title[:64],
                                            performer=s.info.uploader[:64] or None, duration=s.info.duration)
        if sent is not None:
            fid = sent.video.file_id if sent.video else (sent.audio.file_id if sent.audio else None)
            if fid:
                await repo.cache_put(ck, fid, s.info.title, s.info.duration)
        elif path.stat().st_size <= 10 * 1024 * 1024:
            await bot.send_photo(chat, file, caption=caption)
        else:
            await bot.send_document(chat, file, caption=caption)
        await repo.finish_download(dl_id, True)
        await repo.platform_ok(s.platform.name)
    except MediaError as e:
        await repo.finish_download(dl_id, False, e.detail)
        if e.kind == "generic":
            await repo.platform_error(s.platform.name, e.detail)
        await cb.message.answer(e.user_message)
    except Exception as e:
        log.exception("yuklash/yuborish xatosi")
        await repo.finish_download(dl_id, False, str(e))
        await repo.platform_error(s.platform.name, str(e))
        await cb.message.answer("⚠️ Faylni yuborib bo'lmadi. Boshqa sifatni sinab ko'ring.")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        ACTIVE.discard(uid)
        try:
            await status.delete()
        except Exception:
            pass
