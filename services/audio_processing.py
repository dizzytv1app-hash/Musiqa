import asyncio
import logging
from pathlib import Path

from services.base import MediaError

log = logging.getLogger(__name__)

# Tezlik o'zgarganda ovoz balandligi ham o'zgaradi (Slowed/Nightcore uslubi). Asos: 44100 Hz.
REVERB = "aecho=0.8:0.9:40|70|110|160:0.4|0.35|0.3|0.25"
NORM = "aresample=44100"

# kod: (nomi, ffmpeg filtri)
PROCESSED = {
    "sl": ("Slowed", f"{NORM},asetrate=37485,{NORM}"),
    "su": ("Speed Up", f"{NORM},asetrate=55125,{NORM}"),
    "rv": ("Reverb", f"{NORM},{REVERB}"),
    "sr": ("Slowed + Reverb", f"{NORM},asetrate=37485,{NORM},{REVERB}"),
    "nc": ("Nightcore", f"{NORM},asetrate=59535,{NORM}"),
    "bb": ("Bass Boost", f"{NORM},bass=g=10:f=100,alimiter=limit=0.95"),
}


async def process(src: Path, code: str, bitrate: int, workdir: Path) -> Path:
    label, af = PROCESSED[code]
    out = workdir / f"{code}.mp3"
    cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-af", af, "-ac", "2",
           "-c:a", "libmp3lame", "-b:a", f"{bitrate}k", str(out)]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        _, err = await asyncio.wait_for(proc.communicate(), timeout=240)
    except FileNotFoundError:
        raise MediaError("⚠️ Serverda ffmpeg o'rnatilmagan.", "ffmpeg not found", "generic")
    except asyncio.TimeoutError:
        proc.kill()
        raise MediaError("⚠️ Ishlov berish juda uzoq cho'zildi.", "ffmpeg timeout", "generic")
    if proc.returncode != 0 or not out.exists():
        detail = (err or b"").decode(errors="ignore")[-300:]
        log.warning("ffmpeg xato (%s): %s", code, detail)
        raise MediaError("⚠️ Audioga ishlov berib bo'lmadi.", detail, "generic")
    return out
