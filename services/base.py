import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp
import yt_dlp

import config

log = logging.getLogger(__name__)

IMAGE_EXT = {"jpg", "jpeg", "png", "webp"}
VIDEO_EXT = {"mp4", "webm", "mov", "mkv", "m4v", "3gp"}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


class MediaError(Exception):
    """kind: private | notfound | toolarge | nomedia | generic"""

    def __init__(self, user_message: str, detail: str = "", kind: str = "generic"):
        super().__init__(user_message)
        self.user_message = user_message
        self.detail = detail or user_message
        self.kind = kind


def classify(err: str) -> MediaError:
    e = err.lower()
    if "no video" in e:
        return MediaError("🖼 Bu postda video yo'q. Rasm postlarini yuklash bu manba uchun hozircha ishlamasligi mumkin.", err, "nomedia")
    if any(k in e for k in ("private", "login", "log in", "sign in", "cookies", "authentication",
                            "age-restricted", "confirm your age", "not a bot")):
        return MediaError("🔒 Bu kontent yopiq yoki kirish talab qiladi. Faqat ochiq kontent yuklanadi.", err, "private")
    if any(k in e for k in ("unavailable", "removed", "deleted", "not found", "404", "does not exist")):
        return MediaError("❌ Kontent topilmadi yoki o'chirilgan. Havolani tekshiring.", err, "notfound")
    if any(k in e for k in ("geo", "your country", "your location")):
        return MediaError("🌍 Bu kontent hududingizda mavjud emas.", err, "private")
    if "larger than max-filesize" in e:
        return MediaError("📦 Fayl juda katta. Pastroq sifatni tanlang.", err, "toolarge")
    if "unsupported url" in e:
        return MediaError("❌ Bu havola turi qo'llab-quvvatlanmaydi.", err, "notfound")
    return MediaError("⚠️ Hozir yuklab bo'lmadi. Birozdan keyin qayta urinib ko'ring.", err, "generic")


@dataclass
class MediaInfo:
    platform: str
    url: str
    title: str
    uploader: str = ""
    duration: int | None = None
    thumbnail: str | None = None
    video_options: list = field(default_factory=list)   # [(key, size_bytes|None)]
    has_audio: bool = False
    image_url: str | None = None
    image_res: str = ""
    album_count: int = 1
    skipped_large: bool = False


def _fsize(f: dict) -> int:
    return f.get("filesize") or f.get("filesize_approx") or 0


class Platform:
    name = ""
    title = ""
    domains: tuple = ()
    extra_opts: dict = {}

    def match(self, host: str) -> bool:
        return any(host == d or host.endswith("." + d) for d in self.domains)

    def _opts(self, download: bool = False) -> dict:
        opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 20,
                "retries": 2, "fragment_retries": 2, "skip_unavailable_fragments": True,
                "check_formats": False, **self.extra_opts}
        if config.COOKIES_FILE and Path(config.COOKIES_FILE).is_file():
            opts["cookiefile"] = config.COOKIES_FILE
        if download:
            opts["playlist_items"] = "1"
            opts["concurrent_fragment_downloads"] = 8   # bo'laklarni parallel yuklash
            opts["http_chunk_size"] = 10 * 1024 * 1024  # YouTube tezlik cheklovini kamaytiradi
        return opts

    # ---------- ma'lumot olish ----------
    async def get_info(self, url: str) -> MediaInfo:
        try:
            raw = await asyncio.to_thread(self._extract, url)
        except MediaError:
            raise
        except Exception as e:  # yt_dlp.utils.DownloadError va boshqalar
            log.warning("[%s] extract xato: %s", self.name, e)
            raise classify(str(e)) from e
        return self._parse(url, raw)

    def _extract(self, url: str) -> dict:
        with yt_dlp.YoutubeDL(self._opts()) as ydl:
            raw = ydl.extract_info(url, download=False)
        if not raw:
            raise MediaError("❌ Kontent topilmadi.", "empty info", "notfound")
        return raw

    def _parse(self, url: str, raw: dict) -> MediaInfo:
        count = 1
        if raw.get("_type") == "playlist":
            entries = [e for e in (raw.get("entries") or []) if e]
            if not entries:
                raise MediaError("❌ Kontent topilmadi.", "empty playlist", "notfound")
            count = len(entries)
            raw = entries[0]

        formats = raw.get("formats") or []
        video_fmts = [f for f in formats if f.get("vcodec") != "none" and f.get("ext") in VIDEO_EXT]
        audio_only = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
        limit = config.MAX_FILE_MB * 1024 * 1024

        options, skipped = [], False
        heights = sorted({f["height"] for f in video_fmts if f.get("height") and f["height"] >= 144}, reverse=True)[:6]
        best_audio = max((_fsize(f) for f in audio_only), default=0)
        for h in heights:
            cands = [f for f in video_fmts if f.get("height") == h]
            vs = max((_fsize(f) for f in cands), default=0)
            progressive = any(f.get("acodec") not in (None, "none") for f in cands)
            size = (vs if progressive else vs + best_audio) if vs else None
            if size and size > limit:
                skipped = True
                continue
            options.append((str(h), size))
        if not heights and (video_fmts or (not formats and raw.get("url") and raw.get("ext") in VIDEO_EXT)):
            options.append(("best", max((_fsize(f) for f in video_fmts), default=0) or None))

        image_url, image_res = None, ""
        if not options and not audio_only and not skipped:
            imgs = [f for f in formats if f.get("ext") in IMAGE_EXT and f.get("url")]
            if imgs:
                best = max(imgs, key=lambda f: (f.get("width") or 0))
                image_url, w, h = best["url"], best.get("width"), best.get("height")
            elif raw.get("ext") in IMAGE_EXT and raw.get("url"):
                image_url, w, h = raw["url"], raw.get("width"), raw.get("height")
            else:
                thumbs = [t for t in (raw.get("thumbnails") or []) if t.get("url")]
                best = max(thumbs, key=lambda t: (t.get("width") or 0, t.get("preference") or 0), default=None)
                image_url, w, h = (best["url"], best.get("width"), best.get("height")) if best else (None, None, None)
            if image_url and w and h:
                image_res = f"{w}x{h}"

        has_audio = bool(video_fmts or audio_only or options) 
        if not options and not has_audio and not image_url:
            raise MediaError("❌ Yuklab olish mumkin bo'lgan media topilmadi.", "no formats", "nomedia")

        return MediaInfo(
            platform=self.name, url=url, title=(raw.get("title") or "Nomsiz")[:200],
            uploader=raw.get("uploader") or raw.get("channel") or "",
            duration=int(raw["duration"]) if raw.get("duration") else None,
            thumbnail=raw.get("thumbnail"), video_options=options, has_audio=has_audio,
            image_url=image_url, image_res=image_res, album_count=count, skipped_large=skipped,
        )

    # ---------- yuklab olish ----------
    @staticmethod
    def video_selector(key: str) -> str:
        if key == "best":
            return "bv*[vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b"
        h = int(key)
        return (f"bv*[height<={h}][vcodec^=avc1]+ba[ext=m4a]/b[height<={h}][ext=mp4]/"
                f"bv*[height<={h}]+ba/b[height<={h}]")

    async def download(self, info: MediaInfo, kind: str, key: str, bitrate: int,
                       workdir: Path, max_bytes: int) -> Path:
        if kind == "i":
            return await self._fetch_image(info.image_url, workdir, max_bytes)
        opts = self._opts(download=True)
        opts.update({"outtmpl": str(workdir / "%(id).60s.%(ext)s"), "max_filesize": max_bytes})
        if kind == "a":
            opts.update({"format": "bestaudio[abr<=192]/bestaudio/best", "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": str(bitrate)}]})
        else:
            opts.update({"format": self.video_selector(key), "merge_output_format": "mp4"})
        try:
            await asyncio.to_thread(self._run_download, info.url, opts)
        except Exception as e:
            log.warning("[%s] download xato: %s", self.name, e)
            raise classify(str(e)) from e

        files = [p for p in workdir.iterdir() if p.is_file() and p.suffix not in (".part", ".ytdl", ".json")]
        if not files:
            raise MediaError("📦 Fayl juda katta yoki yuklanmadi. Pastroq sifatni tanlang.", "no output file", "toolarge")
        path = max(files, key=lambda p: p.stat().st_size)
        if path.stat().st_size > max_bytes:
            raise MediaError("📦 Fayl Telegram limitidan katta. Pastroq sifatni tanlang.", "too large", "toolarge")
        return path

    async def download_direct(self, url: str, workdir: Path, max_bytes: int, height: int = 720):
        """Ma'lumot olish va yuklashni BITTA yt-dlp chaqiruvida qiladi (tezroq). (fayl, info) qaytaradi."""
        opts = self._opts(download=True)
        opts.update({"outtmpl": str(workdir / "%(id).60s.%(ext)s"), "max_filesize": max_bytes,
                     "format": self.video_selector(str(height)), "merge_output_format": "mp4"})

        def run():
            with yt_dlp.YoutubeDL(opts) as ydl:
                return ydl.extract_info(url, download=True)

        try:
            raw = await asyncio.to_thread(run)
        except Exception as e:
            log.warning("[%s] direct download xato: %s", self.name, e)
            raise classify(str(e)) from e
        if raw and raw.get("_type") == "playlist":
            raw = next((e for e in (raw.get("entries") or []) if e), None)
        files = [p for p in workdir.iterdir() if p.is_file() and p.suffix not in (".part", ".ytdl", ".json")]
        if not raw or not files:
            raise MediaError("📦 Fayl juda katta yoki yuklanmadi.", "no output file", "toolarge")
        path = max(files, key=lambda p: p.stat().st_size)
        if path.stat().st_size > max_bytes:
            raise MediaError("📦 Fayl Telegram limitidan katta.", "too large", "toolarge")
        return path, raw

    @staticmethod
    def _run_download(url: str, opts: dict) -> None:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])

    @staticmethod
    async def _fetch_image(url: str, workdir: Path, max_bytes: int) -> Path:
        timeout = aiohttp.ClientTimeout(total=60)
        async with aiohttp.ClientSession(timeout=timeout, headers={"User-Agent": UA}) as s:
            async with s.get(url) as r:
                if r.status != 200:
                    raise MediaError("⚠️ Rasmni yuklab bo'lmadi.", f"http {r.status}", "generic")
                ctype = r.headers.get("Content-Type", "")
                ext = "png" if "png" in ctype else "webp" if "webp" in ctype else "jpg"
                path, size = workdir / f"image.{ext}", 0
                with open(path, "wb") as f:
                    async for chunk in r.content.iter_chunked(65536):
                        size += len(chunk)
                        if size > max_bytes:
                            raise MediaError("📦 Rasm juda katta.", "image too large", "toolarge")
                        f.write(chunk)
        return path
