from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup

QUALITY_LABEL = {"high": "Yuqori (320 kbps)", "medium": "O'rta (192 kbps)", "low": "Past (128 kbps)"}


def settings_kb(notifications: bool, quality: str) -> InlineKeyboardMarkup:
    n = "yoqilgan" if notifications else "o'chirilgan"
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text=f"🔔 Bildirishnomalar: {n}", callback_data="set:notif")],
        [B(text=f"🎧 Audio sifati: {QUALITY_LABEL.get(quality, quality)}", callback_data="set:quality")],
    ])


def pager_row(prefix: str, page: int, pages: int) -> list[B]:
    row = []
    if page > 0:
        row.append(B(text="⬅️", callback_data=f"{prefix}:{page - 1}"))
    row.append(B(text=f"{page + 1}/{pages}", callback_data="noop"))
    if page < pages - 1:
        row.append(B(text="➡️", callback_data=f"{prefix}:{page + 1}"))
    return row


def pager_kb(prefix: str, page: int, pages: int) -> InlineKeyboardMarkup | None:
    if pages <= 1:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[pager_row(prefix, page, pages)])


def subscription_kb(channels) -> InlineKeyboardMarkup:
    rows = [[B(text=f"📢 {c['title'] or 'Kanal'}", url=c["link"])] for c in channels]
    rows.append([B(text="✅ Tekshirish", callback_data="sub:check")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
