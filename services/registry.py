from urllib.parse import urlparse

from services.base import Platform
from services.facebook import Facebook
from services.instagram import Instagram
from services.pinterest import Pinterest
from services.tiktok import TikTok
from services.youtube import YouTube

PLATFORMS: list[Platform] = [YouTube(), TikTok(), Instagram(), Facebook(), Pinterest()]


def detect(url: str) -> Platform | None:
    host = (urlparse(url).hostname or "").lower()
    for p in PLATFORMS:
        if p.match(host):
            return p
    return None
