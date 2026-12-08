from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

router = Router()

WELCOME = (
    "🔥 Assalomu alaykum! MEDIA BOT'ga xush kelibsiz!\n\n"
    "Bot orqali quyidagilarni yuklab olishingiz mumkin:\n\n"
    "📱 <b>MEDIA YUKLASH:</b>\n\n"
    "• Instagram — post, video va rasmlar;\n"
    "• TikTok — videolar va audio;\n"
    "• YouTube — videolar, Shorts va audio;\n"
    "• Facebook — video va rasmlar;\n"
    "• Pinterest — video va rasmlar.\n\n"
    "🎵 <b>SHAZAM FUNKSIYASI:</b>\n\n"
    "• Qo'shiq nomi yoki ijrochi ismi;\n"
    "• Qo'shiq matni;\n"
    "• Ovozli xabar;\n"
    "• Video;\n"
    "• Audio;\n"
    "• Video xabar.\n\n"
    "🎧 <b>MUSIQA IMKONIYATLARI:</b>\n\n"
    "• 10 tagacha musiqa qidirish;\n"
    "• Original va boshqa versiyalar;\n"
    "• Slowed, Speed Up, Reverb va Remix;\n"
    "• O'xshash musiqalar.\n\n"
    "🚀 Yuklab olmoqchi bo'lgan media havolasini yuboring yoki musiqa nomini yozing!"
)


@router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(WELCOME)
