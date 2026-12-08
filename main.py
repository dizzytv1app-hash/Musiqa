import asyncio
import shutil
import logging
from logging.handlers import RotatingFileHandler

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramConflictError

import config
from database.db import db
from database import repo
from middlewares.base import BaseGuard
from aiogram.types import BotCommand
from aiogram.client.session.aiohttp import AiohttpSession
from handlers import start, help as help_h, profile, settings, history, saved, media, music, versions, shazam
from handlers import subscription as user_sub
from admin import panel as admin_panel, subscriptions as admin_subs, statistics as admin_stats, users as admin_users, broadcast as admin_bc, sources as admin_src, music as admin_music, admins as admin_admins, settings as admin_settings, wait_sticker as admin_wait


def setup_logging():
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    file_h = RotatingFileHandler(config.LOG_DIR / "bot.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8")
    file_h.setFormatter(fmt)
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    logging.basicConfig(level=logging.INFO, handlers=[file_h, console])


async def main():
    setup_logging()
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env faylini tekshiring.")

    if not shutil.which("ffmpeg"):
        logging.warning("ffmpeg topilmadi: audio (MP3) va video birlashtirish ishlamaydi!")
    await db.connect()
    await repo.seed_super_admins(config.SUPER_ADMIN_IDS)

    bot = Bot(config.BOT_TOKEN, session=AiohttpSession(timeout=300),
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()

    guard = BaseGuard()
    dp.message.outer_middleware(guard)
    dp.callback_query.outer_middleware(guard)

    for r in (admin_panel.router, admin_subs.router, admin_stats.router, admin_users.router, admin_bc.router, admin_src.router, admin_music.router, admin_admins.router, admin_settings.router, admin_wait.router, start.router, help_h.router, user_sub.router, profile.router, settings.router, history.router, saved.router, media.router, music.router, versions.router, shazam.router):
        dp.include_router(r)
    
    await bot.set_my_commands([
        BotCommand(command="saved", description="Saqlangan media"),
        BotCommand(command="history", description="Qidiruv va yuklash tarixi"),
        BotCommand(command="profile", description="Kabinet"),
        BotCommand(command="settings", description="Sozlamalar"),
        BotCommand(command="help", description="Yordam"),
    ])

    try:
        await bot.delete_webhook(drop_pending_updates=False)  # eski webhook bo'lsa, polling to'silmasin
        # Bir xil token bilan faqat bitta getUpdates oqimi ishlashi mumkin.
        # Ikkinchi instance bo'lsa, aiogram'ning cheksiz retry sikliga kirmaymiz.
        try:
            await bot.get_updates(offset=-1, limit=1, timeout=0)
        except TelegramConflictError as e:
            logging.critical("Telegram conflict: boshqa bot instance ishlayapti. "
                             "Render'da faqat bitta Worker qoldiring va lokal botni to'xtating.")
            raise SystemExit(2) from e
        await dp.start_polling(bot)
    finally:
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
