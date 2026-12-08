from aiogram.filters import BaseFilter
from database import repo


class HasPerm(BaseFilter):
    """perm=None: har qanday admin. Aks holda shu huquqi bor admin yoki Super Admin."""

    def __init__(self, perm: str | None = None):
        self.perm = perm

    async def __call__(self, event, **kwargs) -> bool:
        user = getattr(event, "from_user", None)
        return bool(user) and await repo.has_perm(user.id, self.perm)
