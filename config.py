import os
from pathlib import Path
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
SUPER_ADMIN_IDS = [
    int(x) for x in os.getenv("SUPER_ADMIN_IDS", "").replace(" ", "").split(",") if x
]
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "bot.db"))
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "50"))
RATE_LIMIT_SECONDS = float(os.getenv("RATE_LIMIT_SECONDS", "1.0"))

TZ = ZoneInfo("Asia/Tashkent")  # statistika O'zbekiston vaqti bilan
TEMP_DIR = BASE_DIR / "temp"
LOG_DIR = BASE_DIR / "logs"
TEMP_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

COOKIES_FILE = os.getenv("COOKIES_FILE", "")  # ixtiyoriy: cookies.txt yo'li

# Render kabi muhitlarda cookies.txt ni base64 qilib COOKIES_B64 o'zgaruvchisiga qo'ying.
# Persistent disk mavjud bo'lsa, faylni /data/cookies.txt ga yozib saqlaymiz.
_b64 = os.getenv("COOKIES_B64", "").strip()
if _b64 and not (COOKIES_FILE and Path(COOKIES_FILE).is_file()):
    try:
        import base64
        _p = Path(COOKIES_FILE) if COOKIES_FILE else Path("/data/cookies.txt")
        try:
            _p.parent.mkdir(parents=True, exist_ok=True)
            _p.write_bytes(base64.b64decode(_b64, validate=True))
        except (OSError, ValueError):
            import tempfile
            _p = Path(tempfile.gettempdir()) / "cookies.txt"
            _p.write_bytes(base64.b64decode(_b64, validate=True))
        COOKIES_FILE = str(_p)
    except Exception as _e:  # noqa: BLE001
        print(f"COOKIES_B64 o'qilmadi: {_e}")
MAX_CONCURRENT_DOWNLOADS = int(os.getenv("MAX_CONCURRENT_DOWNLOADS", "3"))
