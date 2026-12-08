import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup, Message

from admin.filters import HasPerm
from database import repo
from utils.timeutils import to_local

log = logging.getLogger(__name__)
router = Router()
router.message.filter(HasPerm("broadcast"))
router.callback_query.filter(HasPerm("broadcast"))

RUNNING = False
TASKS: set = set()


class Compose(StatesGroup):
    waiting = State()


def kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(r) for r in rows])


BACK = B(text="⬅️ Orqaga", callback_data="adm:bc")


@router.callback_query(F.data == "adm:bc")
async def menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    markup = kb([B(text="✍️ Yangi xabar", callback_data="adm:bc:new"), B(text="📊 Natijalar", callback_data="adm:bc:res")],
                [B(text="⬅️ Orqaga", callback_data="adm:home")])
    try:
        await cb.message.edit_text("📣 <b>Xabar yuborish</b>", reply_markup=markup)
    except TelegramBadRequest:
        pass
    await cb.answer()


@router.callback_query(F.data == "adm:bc:res")
async def results(cb: CallbackQuery):
    rows = await repo.broadcast_recent(5)
    if rows:
        lines = ["📊 <b>Oxirgi yuborishlar</b>\n"] + [
            f"#{r['id']} · {to_local(r['created_at'])}\njami {r['total']}, ✅ {r['sent']}, ❌ {r['failed']}"
            for r in rows]
        text = "\n".join(lines)
    else:
        text = "📊 Hali xabar yuborilmagan."
    if RUNNING:
        text += "\n\n⏳ Hozir yuborish davom etmoqda."
    try:
        await cb.message.edit_text(text, reply_markup=kb([BACK]))
    except TelegramBadRequest:
        pass
    await cb.answer()


@router.callback_query(F.data == "adm:bc:new")
async def new(cb: CallbackQuery, state: FSMContext):
    if RUNNING:
        return await cb.answer("⏳ Avvalgi yuborish hali tugamagan.", show_alert=True)
    await state.set_state(Compose.waiting)
    await cb.message.edit_text("✍️ Yuboriladigan xabarni jo'nating: <b>matn</b>, <b>rasm</b> yoki <b>video</b> (izoh bilan).",
                               reply_markup=kb([B(text="❌ Bekor qilish", callback_data="adm:bc")]))
    await cb.answer()


@router.message(Compose.waiting)
async def got_message(message: Message, state: FSMContext):
    if not (message.text or message.photo or message.video):
        return await message.answer("❌ Faqat matn, rasm yoki video yuborish mumkin.")
    counts = await repo.broadcast_counts()
    await state.update_data(chat_id=message.chat.id, message_id=message.message_id)
    await message.answer(
        f"Yuqoridagi xabar <b>{counts['targets']}</b> ta foydalanuvchiga yuboriladi.\n"
        f"(Bloklanganlar va bildirishnomani o'chirganlar — {counts['skipped']} ta — chiqarilgan.)",
        reply_markup=kb([B(text="✅ Yuborish", callback_data="adm:bc:go"), B(text="❌ Bekor qilish", callback_data="adm:bc")]))


async def send_one(bot: Bot, uid: int, chat_id: int, message_id: int) -> bool:
    for _ in range(3):
        try:
            await bot.copy_message(uid, chat_id, message_id)
            return True
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
        except (TelegramForbiddenError, TelegramBadRequest):
            return False
        except Exception:
            return False
    return False


async def run(bot: Bot, admin_id: int, src_chat: int, src_msg: int, status: Message):
    global RUNNING
    RUNNING = True
    sent = failed = 0
    bid = None
    try:
        ids = await repo.broadcast_targets()
        bid = await repo.broadcast_create(admin_id, len(ids))
        for i, uid in enumerate(ids, 1):
            if await send_one(bot, uid, src_chat, src_msg):
                sent += 1
            else:
                failed += 1
            if i % 100 == 0:
                try:
                    await status.edit_text(f"⏳ Yuborilmoqda: {i}/{len(ids)}")
                except Exception:
                    pass
            await asyncio.sleep(0.05)  # Telegram limiti (~30 xabar/soniya) dan past
    except Exception:
        log.exception("broadcast xatosi")
    finally:
        if bid:
            await repo.broadcast_finish(bid, sent, failed)
        RUNNING = False
        try:
            await bot.send_message(admin_id, f"✅ Yuborish tugadi.\nYuborildi: {sent}\nXato: {failed}")
        except Exception:
            pass


@router.callback_query(F.data == "adm:bc:go")
async def go(cb: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    if not data.get("message_id"):
        return await cb.answer("Eskirgan. Qaytadan boshlang.", show_alert=True)
    if RUNNING:
        return await cb.answer("⏳ Avvalgi yuborish hali tugamagan.", show_alert=True)
    await state.clear()
    await cb.message.edit_text("🚀 Yuborish boshlandi. Tugagach xabar beraman.")
    await cb.answer()
    task = asyncio.create_task(run(bot, cb.from_user.id, data["chat_id"], data["message_id"], cb.message))
    TASKS.add(task)
    task.add_done_callback(TASKS.discard)
