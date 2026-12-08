import logging

from aiogram import Bot

from database import repo

log = logging.getLogger(__name__)


class Waiting:
    """Qidirish/yuklash paytida animatsiyali qum soat stikerini ko'rsatadi.

    Admin /qumsoat orqali stiker o'rnatmaguncha hech narsa qilmaydi (avvalgi holat).
    """

    def __init__(self, bot: Bot, chat_id: int):
        self.bot, self.chat_id, self.msg = bot, chat_id, None

    async def __aenter__(self):
        try:
            file_id = await repo.get_setting("wait_sticker")
            if file_id:
                self.msg = await self.bot.send_sticker(self.chat_id, file_id, disable_notification=True)
        except Exception as e:  # stiker yuborilmasa, jarayon to'xtamaydi
            log.warning("qum soat stikeri yuborilmadi: %s", e)
        return self

    async def __aexit__(self, *exc):
        if self.msg:
            try:
                await self.msg.delete()
            except Exception:
                pass
        return False
