import asyncio
import logging
import time

from database import repo

log = logging.getLogger(__name__)

OK_TTL = 60            # muvaffaqiyatli tekshiruv 60 soniya eslab qolinadi
_ok: dict[int, float] = {}
_warned: dict[int, float] = {}


def is_member(m) -> bool:
    status = str(getattr(m.status, "value", m.status))
    return status in ("creator", "administrator", "member") or (
        status == "restricted" and bool(getattr(m, "is_member", False)))


async def _check(bot, ch, user_id: int):
    """True/False; tekshirib bo'lmasa None (bot kanalda admin emas va hokazo) — foydalanuvchi to'silmaydi."""
    try:
        if is_member(await bot.get_chat_member(ch["chat_id"], user_id)):
            return True
        # a'zo emas: zayafkali kanalda zayafka yuborgan bo'lsa ham obuna o'tgan hisoblanadi
        return await repo.has_join_request(ch["chat_id"], user_id)
    except Exception as e:
        now = time.time()
        if now - _warned.get(ch["chat_id"], 0) > 3600:
            _warned[ch["chat_id"]] = now
            log.warning("obuna tekshirib bo'lmadi (%s): %s", ch["chat_id"], e)
            await repo.log_error("subscription", f"{ch['title']} ({ch['chat_id']}): {e}")
        return None


async def missing_channels(bot, user_id: int, use_cache: bool = True) -> list:
    now = time.time()
    if use_cache and now - _ok.get(user_id, 0) < OK_TTL:
        return []
    channels = await repo.list_channels()
    if not channels:
        return []
    results = await asyncio.gather(*(_check(bot, c, user_id) for c in channels))
    missing = [c for c, r in zip(channels, results) if r is False]
    if missing:
        _ok.pop(user_id, None)
    else:
        if len(_ok) > 20000:
            _ok.clear()
        _ok[user_id] = now
    return missing
