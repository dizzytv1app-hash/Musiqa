import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path

from services.music_search import Track, search_tracks

log = logging.getLogger(__name__)


@dataclass
class Identified:
    key: str
    title: str
    artist: str
    url: str = ""


async def extract_sample(src: Path, dst: Path, start: int, dur: int = 15) -> bool:
    """Audio/video fayldan qisqa mono WAV namuna ajratadi (video bo'lsa, ovozini oladi)."""
    cmd = ["ffmpeg", "-y", "-ss", str(start), "-t", str(dur), "-i", str(src),
           "-vn", "-ac", "1", "-ar", "44100", str(dst)]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        await asyncio.wait_for(proc.communicate(), timeout=60)
    except (FileNotFoundError, asyncio.TimeoutError):
        return False
    return proc.returncode == 0 and dst.exists() and dst.stat().st_size > 20000


async def identify(src: Path, workdir: Path) -> Identified | None:
    """Ikki urinish: boshidan va 25-soniyadan. Topilmasa None; xizmat ishlamasa istisno."""
    from shazamio import Shazam  # kechiktirilgan import: o'rnatilmagan bo'lsa bot baribir ishlaydi
    shazam = Shazam()
    recognize = getattr(shazam, "recognize", None) or shazam.recognize_song
    for i, start in enumerate((0, 25)):
        sample = workdir / f"sample{i}.wav"
        if not await extract_sample(src, sample, start):
            continue
        out = await asyncio.wait_for(recognize(str(sample)), timeout=40)
        track = (out or {}).get("track")
        if track and track.get("title"):
            return Identified(str(track.get("key", "")), track["title"], track.get("subtitle", ""),
                              track.get("url", ""))
    return None


async def find_similar(info: dict) -> tuple[list[Track], str]:
    """Qaytaradi: (treklar, tur). tur: 'related' (Shazam tavsiyasi) yoki 'artist' (zaxira)."""
    pairs = []
    if info.get("key"):
        try:
            from shazamio import Shazam
            data = await asyncio.wait_for(Shazam().related_tracks(track_id=int(info["key"]), limit=12), 20)
            pairs = [(t.get("title", ""), t.get("subtitle", "")) for t in (data or {}).get("tracks", [])
                     if t.get("title")]
        except Exception as e:
            log.warning("shazam related xato: %s", e)

    if pairs:
        sem = asyncio.Semaphore(4)

        async def one(p):
            async with sem:
                try:
                    r = await search_tracks(f"{p[1]} {p[0]}".strip(), 1)
                except Exception:
                    return None
                return r[0] if r else None

        found = [t for t in await asyncio.gather(*(one(p) for p in pairs)) if t]
        seen, tracks = set(), []
        for t in found:
            if t.id not in seen:
                seen.add(t.id)
                tracks.append(t)
        if tracks:
            return tracks[:10], "related"

    tracks = await search_tracks(info.get("artist") or info.get("title", ""), 20)
    title = info.get("title", "").lower()
    return [t for t in tracks if title not in t.title.lower()][:10], "artist"
