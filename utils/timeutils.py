from datetime import datetime, timezone
import config

FMT = "%Y-%m-%d %H:%M:%S"


def today_start_utc() -> str:
    """O'zbekiston vaqti bo'yicha bugungi kun boshlanishi (UTC formatida, bazadagi vaqt bilan solishtirish uchun)."""
    now_local = datetime.now(config.TZ)
    start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start_local.astimezone(timezone.utc).strftime(FMT)


def to_local(utc_str: str) -> str:
    dt = datetime.strptime(utc_str, FMT).replace(tzinfo=timezone.utc)
    return dt.astimezone(config.TZ).strftime("%d.%m.%Y %H:%M")
