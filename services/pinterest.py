import re
from services.base import Platform

_RE = re.compile(r"(^|\.)pinterest\.[a-z.]+$")


class Pinterest(Platform):
    name = "pinterest"
    title = "Pinterest"
    domains = ("pin.it",)

    def match(self, host: str) -> bool:
        return super().match(host) or bool(_RE.search(host))
