from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from admin import panel
from admin.filters import HasPerm
from database import repo

router = Router()
router.message.filter(HasPerm("settings"))

PROMPT = ("⏳ <b>Aylanuvchi qum soat</b>\n\n"
          "Animatsiyali qum soat stikerini yoki emojisini yuboring.\n"
          "Eskicha holatga qaytarish uchun <code>-</code> yuboring.")


class Wait(StatesGroup):
    waiting = State()


@router.message(Command("qumsoat"))
@router.message(F.text == panel.WAIT_BTN)
async def ask(message: Message, state: FSMContext):
    await state.set_state(Wait.waiting)
    await message.answer(PROMPT)


@router.message(Wait.waiting)
async def got(message: Message, state: FSMContext, bot: Bot):
    if message.text and message.text.strip() == "-":
        await repo.set_setting("wait_sticker", "")
        await state.clear()
        return await message.answer("✅ Qum soat o'chirildi, bot avvalgidek ishlaydi.")

    file_id = None
    if message.sticker:
        file_id = message.sticker.file_id
    else:
        ids = [e.custom_emoji_id for e in (message.entities or []) if e.type == "custom_emoji"]
        if ids:
            try:
                stickers = await bot.get_custom_emoji_stickers(ids[:1])
                file_id = stickers[0].file_id if stickers else None
            except Exception:
                file_id = None
    if not file_id:
        return await message.answer("❌ Stiker yoki animatsiyali emoji yuboring (yoki o'chirish uchun «-»).")

    try:  # ishlashini tekshiramiz
        test = await bot.send_sticker(message.chat.id, file_id)
        await test.delete()
    except Exception:
        return await message.answer("❌ Bu stikerni yuborib bo'lmadi. Boshqasini yuboring.")
    await repo.set_setting("wait_sticker", file_id)
    await state.clear()
    await message.answer("✅ Qum soat o'rnatildi. Endi qidirish va yuklash paytida ko'rsatiladi.")
