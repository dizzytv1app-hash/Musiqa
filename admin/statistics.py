import html

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup

from admin.filters import HasPerm
from database import repo

router = Router()
router.callback_query.filter(HasPerm("stats"))

PLATFORM_LABEL = {"youtube": "YouTube", "tiktok": "TikTok", "instagram": "Instagram",
                  "facebook": "Facebook", "pinterest": "Pinterest", "music": "🎵 Musiqa qidiruvi"}


async def render() -> str:
    s = await repo.stats_overview()
    lines = [
        "📊 <b>Statistika</b> (bugun — O'zbekiston vaqti bo'yicha)\n",
        f"👥 Jami foydalanuvchilar: <b>{s['users_total']}</b>",
        f"🆕 Bugungi yangi: <b>{s['users_today']}</b>",
        f"📥 Jami yuklamalar: <b>{s['dl_total']}</b>",
        f"📆 Bugungi yuklamalar: <b>{s['dl_today']}</b>",
        f"❌ Muvaffaqiyatsiz: <b>{s['failed_total']}</b> (bugun {s['failed_today']})",
        f"🟢 Faol foydalanuvchilar: 24 soatda <b>{s['active_24h']}</b>, 7 kunda <b>{s['active_7d']}</b>",
        f"🚫 Bloklangan: {s['blocked']}",
        "\n🌐 <b>Platformalar (muvaffaqiyatli yuklamalar):</b>",
    ]
    if s["platforms"]:
        lines += [f"• {PLATFORM_LABEL.get(p['platform'], p['platform'])} — {p['n']}" for p in s["platforms"]]
    else:
        lines.append("Hali yuklama yo'q.")
    lines.append("\n🎵 <b>Eng ko'p qidirilgan musiqalar:</b>")
    if s["top_music"]:
        lines += [f"{i}. {html.escape(m['q'])[:50]} — {m['n']} marta" for i, m in enumerate(s["top_music"], 1)]
    else:
        lines.append("Hali qidiruv yo'q.")
    return "\n".join(lines)


@router.callback_query(F.data.in_({"adm:stats", "adm:stats:refresh"}))
async def show(cb: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [B(text="🔄 Yangilash", callback_data="adm:stats:refresh")],
        [B(text="⬅️ Orqaga", callback_data="adm:home")],
    ])
    try:
        await cb.message.edit_text(await render(), reply_markup=kb)
        await cb.answer()
    except TelegramBadRequest:  # matn o'zgarmagan
        await cb.answer("✅ Yangilandi, o'zgarish yo'q")
