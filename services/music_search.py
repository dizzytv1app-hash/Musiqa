import asyncio
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import yt_dlp

from services.base import MediaError, MediaInfo, Platform, classify
from services.youtube import YouTube

log = logging.getLogger(__name__)
_yt = YouTube()


class SoundCloud(Platform):
    """YouTube bloklasa ishlatiladigan zaxira manba (cookie talab qilmaydi)."""
    name = "soundcloud"
    title = "SoundCloud"
    domains = ("soundcloud.com",)

    def _opts(self, download: bool = False) -> dict:
        opts = super()._opts(download)
        opts.pop("cookiefile", None)  # YouTube cookie'lari SoundCloud'ga kerak emas
        return opts


_sc = SoundCloud()

# "Requested format is not available" bo'lsa, boshqa YouTube klientlari bilan qayta urinish
_yt_alt = YouTube()
_yt_alt.extra_opts = {"extractor_args": {"youtube": {"player_client": ["tv", "web_safari", "mweb"]}}}


def _needs_youtube_retry(detail: str) -> bool:
    text = detail.lower()
    return any(marker in text for marker in (
        "sign in to confirm", "confirm you're human", "confirm you are human",
        "not a bot", "use --cookies", "format is not available",
    ))

MIN_SEC, MAX_SEC = 30, 600  # 10 daqiqadan uzun yozuvlar (miks, konsert) chiqarilmaydi


@dataclass
class Track:
    id: str
    title: str
    artist: str
    duration: int
    version: str
    source: str = "yt"        # "yt" | "sc"
    page_url: str = ""

    @property
    def url(self) -> str:
        return self.page_url or f"https://www.youtube.com/watch?v={self.id}"


def detect_version(title: str) -> str:
    """Versiya faqat sarlavhadagi kalit so'zlardan aniqlanadi (taxminiy)."""
    t = title.lower()
    has = lambda *k: any(x in t for x in k)
    if has("slowed") and has("reverb"):
        return "Slowed + Reverb"
    if has("slowed"):
        return "Slowed"
    if has("speed up", "sped up", "speedup", "speed-up"):
        return "Speed Up"
    if has("nightcore"):
        return "Nightcore"
    if has("reverb"):
        return "Reverb"
    if has("bass boost"):
        return "Bass Boost"
    if has("remix"):
        return "Remix"
    if has("instrumental"):
        return "Instrumental"
    if has("karaoke"):
        return "Karaoke"
    if has("live"):
        return "Live"
    if has("cover"):
        return "Cover"
    if has("acoustic"):
        return "Acoustic"
    return "Original"


def fmt_duration(sec: int) -> str:
    m, s = divmod(int(sec), 60)
    return f"{m}:{s:02d}"


def _search(query: str, limit: int) -> list[Track]:
    opts = _yt._opts()
    opts.update({"extract_flat": "in_playlist", "noplaylist": False})
    with yt_dlp.YoutubeDL(opts) as ydl:
        raw = ydl.extract_info(f"ytsearch{limit + 10}:{query}", download=False)
    tracks, seen = [], set()
    for e in (raw or {}).get("entries") or []:
        if not e or not e.get("id") or e["id"] in seen:
            continue
        dur = e.get("duration")
        if not dur or not (MIN_SEC <= dur <= MAX_SEC):
            continue
        seen.add(e["id"])
        artist = (e.get("uploader") or e.get("channel") or "").removesuffix(" - Topic")
        title = e.get("title") or "Nomsiz"
        tracks.append(Track(e["id"], title, artist, int(dur), detect_version(title)))
        if len(tracks) >= limit:
            break
    return tracks


def _search_sc(query: str, limit: int) -> list[Track]:
    opts = _sc._opts()
    opts.update({"extract_flat": "in_playlist", "noplaylist": False})
    with yt_dlp.YoutubeDL(opts) as ydl:
        raw = ydl.extract_info(f"scsearch{limit + 10}:{query}", download=False)
    tracks, seen = [], set()
    for e in (raw or {}).get("entries") or []:
        url = (e or {}).get("webpage_url") or (e or {}).get("url") or ""
        if not e or not e.get("id") or not url.startswith("http") or e["id"] in seen:
            continue
        dur = e.get("duration")
        if not dur or not (MIN_SEC <= dur <= MAX_SEC):
            continue
        seen.add(e["id"])
        title = e.get("title") or "Nomsiz"
        artist = e.get("uploader") or e.get("channel") or ""
        tracks.append(Track(f"sc{e['id']}", title, artist, int(dur), detect_version(title), "sc", url))
        if len(tracks) >= limit:
            break
    return tracks


async def search_tracks(query: str, limit: int = 30) -> list[Track]:
    yt_err: Exception | None = None
    try:
        tracks = await asyncio.to_thread(_search, query, limit)
        if tracks:
            return tracks
    except Exception as e:
        yt_err = e
        log.warning("youtube qidiruv xato, SoundCloud'ga o'tilmoqda: %s", e)
    try:
        return await asyncio.to_thread(_search_sc, query, limit)
    except Exception as e:
        log.warning("soundcloud qidiruv xato: %s", e)
        if yt_err is not None:
            raise classify(str(yt_err)) from yt_err
        raise classify(str(e)) from e


async def download_audio(track: Track, bitrate: int, workdir: Path, max_bytes: int) -> Path:
    if track.source == "sc":
        info = MediaInfo(platform="soundcloud", url=track.url, title=track.title)
        return await _sc.download(info, "a", "", bitrate, workdir, max_bytes)
    info = MediaInfo(platform="youtube", url=track.url, title=track.title)
    try:
        try:
            return await _yt.download(info, "a", "", bitrate, workdir, max_bytes)
        except MediaError as e0:
            if not _needs_youtube_retry(e0.detail or ""):
                raise
            log.warning("youtube bloklandi yoki format topilmadi, alternativ klient bilan qayta urinish")
            return await _yt_alt.download(info, "a", "", bitrate, workdir, max_bytes)
    except MediaError as e:
        if e.kind == "toolarge":
            raise
        log.warning("youtube yuklash xato, SoundCloud'dan qidirilmoqda: %s", e.detail)
        for alt in await _find_sc_alternatives(track):
            try:
                sc_info = MediaInfo(platform="soundcloud", url=alt.url, title=alt.title)
                return await _sc.download(sc_info, "a", "", bitrate, workdir, max_bytes)
            except MediaError as e2:  # DRM va boshqa xatolarda keyingi nusxani sinaymiz
                log.warning("soundcloud nusxa o'tmadi (%s): %s", alt.id, e2.detail)
        raise


async def _find_sc_alternatives(t: Track, n: int = 4) -> list[Track]:
    """Shu qo'shiqning SoundCloud'dagi mos nusxalari (eng mosi birinchi)."""
    try:
        q = f"{t.artist} {clean_title(t.title)}".strip()
        res = await asyncio.to_thread(_search_sc, q, 10)
        if not res and t.artist:
            res = await asyncio.to_thread(_search_sc, clean_title(t.title), 10)
    except Exception as e:
        log.warning("soundcloud zaxira qidiruvi xato: %s", e)
        return []
    words = [w for w in re.findall(r"\w+", clean_title(t.title).lower()) if len(w) > 2]
    need = min(2, len(words))
    ok = [r for r in res if sum(w in r.title.lower() for w in words) >= need]
    ok.sort(key=lambda r: (-sum(w in r.title.lower() for w in words), abs(r.duration - t.duration)))
    return ok[:n]


# ---- qidiruv orqali topiladigan versiyalar (yasab bo'lmaydi) ----
import math
import re

SEARCH_VERSIONS = {"rm": ("Remix", "remix"), "in": ("Instrumental", "instrumental"), "ka": ("Karaoke", "karaoke")}
_NOISE = re.compile(r"[\(\[].*?[\)\]]|official|video|audio|lyrics?|\bhd\b|\b4k\b", re.I)


def clean_title(title: str) -> str:
    t = _NOISE.sub(" ", title)
    return " ".join(t.split(" - ")[-1].split()) or title


async def find_version(t: Track, keyword: str) -> list[Track]:
    """Faqat sarlavhasida kalit so'z bor va asl qo'shiqqa mos natijalar qaytariladi."""
    base = clean_title(t.title)
    artist = t.artist if t.artist and t.artist.lower() not in t.title.lower() else ""
    results = await search_tracks(f"{artist} {base} {keyword}".strip(), 30)
    words = [w for w in re.findall(r"\w+", base.lower()) if len(w) > 2]
    need = min(3, math.ceil(len(words) / 2)) if words else 0
    out = []
    for r in results:
        low = r.title.lower()
        if r.id != t.id and keyword in low and sum(w in low for w in words) >= need:
            out.append(r)
    return out
