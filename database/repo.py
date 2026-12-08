from database.db import db
from utils.timeutils import today_start_utc


# ---- users ----
async def upsert_user(u) -> None:
    await db.execute(
        """INSERT INTO users(id, username, full_name) VALUES (?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET username=excluded.username,
             full_name=excluded.full_name, last_active=CURRENT_TIMESTAMP""",
        (u.id, u.username, u.full_name),
    )


async def get_user(user_id: int):
    return await db.fetchone("SELECT * FROM users WHERE id=?", (user_id,))


# ---- settings ----
async def get_setting(key: str) -> str:
    row = await db.fetchone("SELECT value FROM bot_settings WHERE key=?", (key,))
    return row["value"] if row else ""


async def set_setting(key: str, value: str) -> None:
    await db.execute(
        "INSERT INTO bot_settings(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


# ---- admins ----
async def is_admin(user_id: int) -> bool:
    return await db.fetchone("SELECT 1 FROM admins WHERE user_id=?", (user_id,)) is not None


async def is_super_admin(user_id: int) -> bool:
    return await db.fetchone(
        "SELECT 1 FROM admins WHERE user_id=? AND is_super=1", (user_id,)
    ) is not None


async def seed_super_admins(ids: list[int]) -> None:
    for uid in ids:
        await db.execute(
            "INSERT INTO admins(user_id, is_super) VALUES (?, 1) "
            "ON CONFLICT(user_id) DO UPDATE SET is_super=1",
            (uid,),
        )


# ---- user settings ----
QUALITY_CYCLE = {"high": "medium", "medium": "low", "low": "high"}


async def toggle_notifications(user_id: int) -> None:
    await db.execute("UPDATE users SET notifications = 1 - notifications WHERE id=?", (user_id,))


async def cycle_quality(user_id: int) -> None:
    row = await get_user(user_id)
    await db.execute("UPDATE users SET audio_quality=? WHERE id=?",
                     (QUALITY_CYCLE.get(row["audio_quality"], "high"), user_id))


async def admin_ids() -> list[int]:
    rows = await db.fetchall("SELECT user_id FROM admins")
    return [r["user_id"] for r in rows]


async def user_stats(user_id: int):
    return await db.fetchone(
        """SELECT
             (SELECT COUNT(*) FROM downloads WHERE user_id=? AND status='success') AS downloads,
             (SELECT COUNT(*) FROM searches WHERE user_id=?) AS searches,
             (SELECT COUNT(*) FROM saved WHERE user_id=?) AS saved""",
        (user_id, user_id, user_id),
    )


# ---- history ----
async def add_search(user_id: int, kind: str, query: str) -> None:
    await db.execute("INSERT INTO searches(user_id, kind, query) VALUES (?, ?, ?)",
                     (user_id, kind, query[:500]))


async def add_download(user_id: int, platform: str, url: str, media_type: str, title: str | None = None) -> int:
    return await db.execute(
        "INSERT INTO downloads(user_id, platform, url, media_type, title) VALUES (?, ?, ?, ?, ?)",
        (user_id, platform, url, media_type, title),
    )


async def finish_download(dl_id: int, ok: bool, error: str | None = None) -> None:
    await db.execute("UPDATE downloads SET status=?, error=? WHERE id=?",
                     ("success" if ok else "failed", (error or "")[:500] or None, dl_id))


async def history_count(user_id: int) -> int:
    row = await db.fetchone(
        "SELECT (SELECT COUNT(*) FROM searches WHERE user_id=?) + "
        "(SELECT COUNT(*) FROM downloads WHERE user_id=?) AS n", (user_id, user_id))
    return row["n"]


async def history_page(user_id: int, limit: int, offset: int):
    return await db.fetchall(
        """SELECT kind AS type, query AS text, '' AS status, created_at FROM searches WHERE user_id=?
           UNION ALL
           SELECT media_type, COALESCE(title, url), status, created_at FROM downloads WHERE user_id=?
           ORDER BY created_at DESC LIMIT ? OFFSET ?""",
        (user_id, user_id, limit, offset),
    )


# ---- saved ----
async def add_saved(user_id: int, title: str, url: str, media_type: str) -> bool:
    if await db.fetchone("SELECT 1 FROM saved WHERE user_id=? AND url=?", (user_id, url)):
        return False
    await db.execute("INSERT INTO saved(user_id, title, url, media_type) VALUES (?, ?, ?, ?)",
                     (user_id, title[:200], url, media_type))
    return True


async def saved_count(user_id: int) -> int:
    return (await db.fetchone("SELECT COUNT(*) AS n FROM saved WHERE user_id=?", (user_id,)))["n"]


async def saved_page(user_id: int, limit: int, offset: int):
    return await db.fetchall(
        "SELECT * FROM saved WHERE user_id=? ORDER BY id DESC LIMIT ? OFFSET ?", (user_id, limit, offset))


async def get_saved(user_id: int, saved_id: int):
    return await db.fetchone("SELECT * FROM saved WHERE id=? AND user_id=?", (saved_id, user_id))


async def delete_saved(user_id: int, saved_id: int) -> None:
    await db.execute("DELETE FROM saved WHERE id=? AND user_id=?", (saved_id, user_id))


# ---- platforms ----
async def platform_enabled(name: str) -> bool:
    row = await db.fetchone("SELECT enabled FROM platforms WHERE name=?", (name,))
    return bool(row["enabled"]) if row else False


async def platform_ok(name: str) -> None:
    await db.execute("UPDATE platforms SET last_ok=CURRENT_TIMESTAMP WHERE name=?", (name,))


async def platform_error(name: str, message: str) -> None:
    message = (message or "")[:500]
    await db.execute(
        "UPDATE platforms SET last_error=?, last_error_at=CURRENT_TIMESTAMP WHERE name=?", (message, name))
    await db.execute("INSERT INTO error_log(source, message) VALUES (?, ?)", (name, message))


async def log_error(source: str, message: str) -> None:
    await db.execute("INSERT INTO error_log(source, message) VALUES (?, ?)", (source, (message or "")[:500]))


# ---- majburiy obuna kanallari ----
async def list_channels():
    return await db.fetchall("SELECT * FROM channels ORDER BY id")


async def add_channel(chat_id: int, title: str, link: str) -> None:
    await db.execute(
        "INSERT INTO channels(chat_id, title, link) VALUES (?, ?, ?) "
        "ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title, link=excluded.link",
        (chat_id, title, link))


async def remove_channel(channel_id: int) -> None:
    await db.execute("DELETE FROM channels WHERE id=?", (channel_id,))


# ---- admin huquqlari ----
async def has_perm(user_id: int, perm: str | None = None) -> bool:
    row = await db.fetchone("SELECT is_super, perms FROM admins WHERE user_id=?", (user_id,))
    if not row:
        return False
    if row["is_super"] or perm is None:
        return True
    return perm in (row["perms"] or "").split(",")


# ---- statistika (bugun = O'zbekiston vaqti bo'yicha) ----
async def stats_overview() -> dict:
    t0 = today_start_utc()
    row = await db.fetchone(
        """SELECT
          (SELECT COUNT(*) FROM users) AS users_total,
          (SELECT COUNT(*) FROM users WHERE created_at >= ?) AS users_today,
          (SELECT COUNT(*) FROM downloads WHERE status='success') AS dl_total,
          (SELECT COUNT(*) FROM downloads WHERE status='success' AND created_at >= ?) AS dl_today,
          (SELECT COUNT(*) FROM downloads WHERE status='failed') AS failed_total,
          (SELECT COUNT(*) FROM downloads WHERE status='failed' AND created_at >= ?) AS failed_today,
          (SELECT COUNT(*) FROM users WHERE last_active >= datetime('now', '-1 day')) AS active_24h,
          (SELECT COUNT(*) FROM users WHERE last_active >= datetime('now', '-7 days')) AS active_7d,
          (SELECT COUNT(*) FROM users WHERE is_blocked=1) AS blocked""",
        (t0, t0, t0))
    platforms = await db.fetchall(
        "SELECT platform, COUNT(*) AS n FROM downloads WHERE status='success' "
        "GROUP BY platform ORDER BY n DESC")
    top_music = await db.fetchall(
        "SELECT MIN(query) AS q, COUNT(*) AS n FROM searches WHERE kind='music' "
        "GROUP BY lower(query) ORDER BY n DESC, MAX(id) DESC LIMIT 10")
    return {**dict(row), "platforms": [dict(r) for r in platforms], "top_music": [dict(r) for r in top_music]}


# ---- foydalanuvchilarni boshqarish ----
async def users_count() -> int:
    return (await db.fetchone("SELECT COUNT(*) AS n FROM users"))["n"]


async def users_page(limit: int, offset: int):
    return await db.fetchall(
        "SELECT * FROM users ORDER BY last_active DESC, id DESC LIMIT ? OFFSET ?", (limit, offset))


async def users_search(q: str):
    q = q.strip().lstrip("@")
    uid = int(q) if q.isdigit() else -1
    like = f"%{q}%"
    return await db.fetchall(
        "SELECT * FROM users WHERE id=? OR username LIKE ? OR full_name LIKE ? "
        "ORDER BY last_active DESC LIMIT 10", (uid, like, like))


async def set_blocked(user_id: int, blocked: bool) -> None:
    await db.execute("UPDATE users SET is_blocked=? WHERE id=?", (1 if blocked else 0, user_id))


# ---- xabar yuborish ----
async def broadcast_counts() -> dict:
    row = await db.fetchone(
        "SELECT (SELECT COUNT(*) FROM users WHERE is_blocked=0 AND notifications=1) AS targets, "
        "(SELECT COUNT(*) FROM users) AS total")
    return {"targets": row["targets"], "skipped": row["total"] - row["targets"]}


async def broadcast_targets() -> list[int]:
    rows = await db.fetchall("SELECT id FROM users WHERE is_blocked=0 AND notifications=1 ORDER BY id")
    return [r["id"] for r in rows]


async def broadcast_create(admin_id: int, total: int) -> int:
    return await db.execute("INSERT INTO broadcasts(admin_id, total) VALUES (?, ?)", (admin_id, total))


async def broadcast_finish(bid: int, sent: int, failed: int) -> None:
    await db.execute("UPDATE broadcasts SET sent=?, failed=? WHERE id=?", (sent, failed, bid))


async def broadcast_recent(limit: int = 5):
    return await db.fetchall("SELECT * FROM broadcasts ORDER BY id DESC LIMIT ?", (limit,))


# ---- manbalar, musiqa tizimi, xatolar ----
async def platforms_status():
    return await db.fetchall("SELECT * FROM platforms ORDER BY name")


async def toggle_platform(name: str) -> None:
    await db.execute("UPDATE platforms SET enabled = 1 - enabled WHERE name=?", (name,))


async def recent_errors(sources: list[str], limit: int = 15):
    marks = ",".join("?" * len(sources))
    return await db.fetchall(
        f"SELECT * FROM error_log WHERE source IN ({marks}) ORDER BY id DESC LIMIT ?", (*sources, limit))


async def count_searches(kind: str, today_only: bool = False) -> int:
    if today_only:
        row = await db.fetchone("SELECT COUNT(*) AS n FROM searches WHERE kind=? AND created_at >= ?",
                                (kind, today_start_utc()))
    else:
        row = await db.fetchone("SELECT COUNT(*) AS n FROM searches WHERE kind=?", (kind,))
    return row["n"]


async def top_music(limit: int = 10):
    return await db.fetchall(
        "SELECT MIN(query) AS q, COUNT(*) AS n FROM searches WHERE kind='music' "
        "GROUP BY lower(query) ORDER BY n DESC, MAX(id) DESC LIMIT ?", (limit,))


# ---- adminlarni boshqarish ----
async def list_admins():
    return await db.fetchall(
        "SELECT a.user_id, a.is_super, a.perms, u.username, u.full_name FROM admins a "
        "LEFT JOIN users u ON u.id=a.user_id ORDER BY a.is_super DESC, a.added_at")


async def get_admin(user_id: int):
    return await db.fetchone("SELECT * FROM admins WHERE user_id=?", (user_id,))


async def add_admin(user_id: int) -> None:
    await db.execute("INSERT OR IGNORE INTO admins(user_id, is_super, perms) VALUES (?, 0, '')", (user_id,))


async def remove_admin(user_id: int) -> None:
    await db.execute("DELETE FROM admins WHERE user_id=?", (user_id,))


async def set_super(user_id: int, flag: bool) -> None:
    await db.execute("UPDATE admins SET is_super=? WHERE user_id=?", (1 if flag else 0, user_id))


async def toggle_perm(user_id: int, perm: str) -> None:
    row = await get_admin(user_id)
    perms = {p for p in (row["perms"] or "").split(",") if p}
    perms.symmetric_difference_update({perm})
    await db.execute("UPDATE admins SET perms=? WHERE user_id=?", (",".join(sorted(perms)), user_id))


async def count_supers() -> int:
    return (await db.fetchone("SELECT COUNT(*) AS n FROM admins WHERE is_super=1"))["n"]


# ---------- yuborilgan fayllar keshi (Telegram file_id) ----------
async def cache_get(key: str):
    return await db.fetchone("SELECT file_id, title, duration FROM file_cache WHERE key=?", (key,))


async def cache_put(key: str, file_id: str, title: str = "", duration: int | None = None) -> None:
    await db.execute(
        "INSERT INTO file_cache(key, file_id, title, duration) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET file_id=excluded.file_id, title=excluded.title, duration=excluded.duration",
        (key, file_id, title, duration),
    )


async def cache_drop(key: str) -> None:
    await db.execute("DELETE FROM file_cache WHERE key=?", (key,))


# ---------- majburiy obuna: zayafkalar (bot ularni qabul QILMAYDI, faqat qayd etadi) ----------
async def add_join_request(chat_id: int, user_id: int) -> None:
    await db.execute("INSERT OR IGNORE INTO join_requests(chat_id, user_id) VALUES (?, ?)", (chat_id, user_id))


async def has_join_request(chat_id: int, user_id: int) -> bool:
    return await db.fetchone(
        "SELECT 1 FROM join_requests WHERE chat_id=? AND user_id=?", (chat_id, user_id)) is not None
