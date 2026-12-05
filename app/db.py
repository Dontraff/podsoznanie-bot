import asyncio
import secrets
from datetime import date, datetime, timedelta, timezone

import aiosqlite

from . import rules
from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    tg_id          INTEGER PRIMARY KEY,
    phone          TEXT NOT NULL UNIQUE,
    name           TEXT NOT NULL,
    birthday       TEXT NOT NULL,
    card_number    TEXT NOT NULL UNIQUE,
    balance        INTEGER NOT NULL DEFAULT 0,
    visits         INTEGER NOT NULL DEFAULT 0,
    total_spent    INTEGER NOT NULL DEFAULT 0,
    bday_notified  INTEGER,
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS purchases (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL REFERENCES users(tg_id),
    staff_id         INTEGER NOT NULL,
    check_amount     INTEGER NOT NULL,
    points_spent     INTEGER NOT NULL,
    paid_amount      INTEGER NOT NULL,
    percent          INTEGER NOT NULL,
    earned           INTEGER NOT NULL,
    idempotency_key  TEXT NOT NULL UNIQUE,
    canceled_at      TEXT,
    canceled_by      INTEGER,
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(tg_id),
    type         TEXT NOT NULL CHECK (type IN ('earn', 'spend', 'manual', 'cancel')),
    amount       INTEGER NOT NULL,
    purchase_id  INTEGER REFERENCES purchases(id),
    staff_id     INTEGER,
    comment      TEXT,
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_tx_user ON transactions(user_id, id DESC);

CREATE TABLE IF NOT EXISTS staff (
    tg_id     INTEGER PRIMARY KEY,
    role      TEXT NOT NULL CHECK (role IN ('cashier', 'admin')),
    added_by  INTEGER,
    added_at  TEXT NOT NULL
);
"""


class LoyaltyError(Exception):
    pass


_conn: aiosqlite.Connection | None = None
_write_lock = asyncio.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today() -> date:
    return datetime.now(settings.tz).date()


def normalize_phone(raw: str) -> str:
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    return "+" + digits


def is_owner(tg_id: int) -> bool:
    return tg_id in settings.admin_ids


async def init() -> None:
    global _conn
    if _conn is not None:
        return
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    _conn = await aiosqlite.connect(settings.db_path)
    _conn.row_factory = aiosqlite.Row
    await _conn.execute("PRAGMA journal_mode=WAL")
    await _conn.execute("PRAGMA foreign_keys=ON")
    await _conn.executescript(SCHEMA)
    async with _conn.execute("PRAGMA table_info(users)") as cur:
        cols = {r[1] for r in await cur.fetchall()}
    if "visits" not in cols:
        await _conn.execute("ALTER TABLE users ADD COLUMN visits INTEGER NOT NULL DEFAULT 0")
        await _conn.execute(
            "UPDATE users SET visits = ("
            "SELECT COUNT(*) FROM purchases p "
            "WHERE p.user_id = users.tg_id AND p.canceled_at IS NULL)"
        )
    await _conn.commit()


async def close() -> None:
    global _conn
    if _conn:
        await _conn.close()
        _conn = None


def _db() -> aiosqlite.Connection:
    assert _conn is not None, "db.init() не вызван"
    return _conn


async def _one(sql: str, *args) -> dict | None:
    async with _db().execute(sql, args) as cur:
        row = await cur.fetchone()
    return dict(row) if row else None


async def _all(sql: str, *args) -> list[dict]:
    async with _db().execute(sql, args) as cur:
        return [dict(r) for r in await cur.fetchall()]


def _visits(user: dict) -> int:
    return int(user.get("visits") or 0)


# ---------- users ----------

async def get_user(tg_id: int) -> dict | None:
    return await _one("SELECT * FROM users WHERE tg_id = ?", tg_id)


async def find_user(query: str) -> dict | None:
    digits = "".join(ch for ch in query if ch.isdigit())
    if not digits:
        q = query.strip()
        if len(q) >= 2:
            return await _one(
                "SELECT * FROM users WHERE name LIKE ? COLLATE NOCASE LIMIT 1",
                f"%{q}%",
            )
        return None
    if len(digits) == 8:
        user = await _one("SELECT * FROM users WHERE card_number = ?", digits)
        if user:
            return user
    if len(digits) >= 10:
        return await _one("SELECT * FROM users WHERE phone = ?", normalize_phone(digits))
    return None


async def list_guests(q: str | None, limit: int, offset: int) -> list[dict]:
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    raw = (q or "").strip()
    if raw:
        digits = "".join(ch for ch in raw if ch.isdigit())
        if len(digits) == 8:
            row = await _one("SELECT * FROM users WHERE card_number = ?", digits)
            return [row] if row else []
        if len(digits) >= 10:
            row = await _one("SELECT * FROM users WHERE phone = ?", normalize_phone(digits))
            return [row] if row else []
        if len(raw) >= 2:
            return await _all(
                "SELECT * FROM users WHERE name LIKE ? COLLATE NOCASE "
                "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                f"%{raw}%", limit, offset,
            )
        return []
    return await _all(
        "SELECT * FROM users ORDER BY created_at DESC LIMIT ? OFFSET ?",
        limit, offset,
    )


# Новые: 0–1 визит; постоянные: от 2 визитов. Сводка по умолчанию — неделя.
STATS_REGULAR_FROM = 2
STATS_PERIOD_DAYS = 7
STATS_MONTH_DAYS = 30


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _week_slices(start: datetime, end: datetime) -> list[tuple[datetime, datetime, str]]:
    """Окна по 7 дней от start к end, в TZ клуба. Метка: ДД.ММ–ДД.ММ."""
    slices: list[tuple[datetime, datetime, str]] = []
    cursor = start
    while cursor < end:
        w_end = min(cursor + timedelta(days=7), end)
        label = f"{cursor.day:02d}.{cursor.month:02d}–{w_end.day:02d}.{w_end.month:02d}"
        slices.append((cursor, w_end, label))
        cursor = w_end
    return slices


async def guest_base_stats(period_days: int = STATS_PERIOD_DAYS) -> dict:
    """Агрегаты для админской «Базы»: финансы и новые/постоянные по визитам."""
    period_days = max(1, min(period_days, 365))
    regular_from = STATS_REGULAR_FROM
    now = datetime.now(settings.tz)
    period_start = now - timedelta(days=period_days)

    totals = await _one(
        "SELECT COUNT(*) AS guests_total, "
        "COALESCE(SUM(total_spent), 0) AS revenue_total, "
        "COALESCE(SUM(balance), 0) AS points_liability, "
        "SUM(CASE WHEN visits < ? THEN 1 ELSE 0 END) AS new_by_visits, "
        "SUM(CASE WHEN visits >= ? THEN 1 ELSE 0 END) AS regular_by_visits, "
        "SUM(CASE WHEN visits = 0 THEN 1 ELSE 0 END) AS never_visited "
        "FROM users",
        regular_from, regular_from,
    )
    since = await _one(
        "SELECT COUNT(*) AS n FROM users WHERE created_at >= ?",
        _iso(period_start),
    )
    period = await _one(
        "SELECT COUNT(*) AS checks, "
        "COALESCE(SUM(paid_amount), 0) AS revenue, "
        "COALESCE(SUM(earned), 0) AS points_earned, "
        "COALESCE(SUM(points_spent), 0) AS points_spent "
        "FROM purchases "
        "WHERE canceled_at IS NULL AND created_at >= ?",
        _iso(period_start),
    )

    weeks: list[dict] = []
    if period_days >= STATS_MONTH_DAYS:
        # последний интервал включительно до now (ISO секунды)
        end_exclusive = now + timedelta(seconds=1)
        for w_start, w_end, label in _week_slices(period_start, end_exclusive):
            fin = await _one(
                "SELECT COUNT(*) AS checks, "
                "COALESCE(SUM(paid_amount), 0) AS revenue, "
                "COALESCE(SUM(earned), 0) AS points_earned, "
                "COALESCE(SUM(points_spent), 0) AS points_spent "
                "FROM purchases "
                "WHERE canceled_at IS NULL AND created_at >= ? AND created_at < ?",
                _iso(w_start), _iso(w_end),
            )
            regs = await _one(
                "SELECT COUNT(*) AS n FROM users WHERE created_at >= ? AND created_at < ?",
                _iso(w_start), _iso(w_end),
            )
            weeks.append({
                "label": label,
                "start": w_start.date().isoformat(),
                "end": w_end.date().isoformat(),
                "revenue": int(fin["revenue"] or 0),
                "checks": int(fin["checks"] or 0),
                "points_earned": int(fin["points_earned"] or 0),
                "points_spent": int(fin["points_spent"] or 0),
                "registrations": int(regs["n"] or 0),
            })

    return {
        "guests_total": int(totals["guests_total"] or 0),
        "never_visited": int(totals["never_visited"] or 0),
        "by_visits": {
            "new": int(totals["new_by_visits"] or 0),
            "regular": int(totals["regular_by_visits"] or 0),
            "regular_from": regular_from,
        },
        "new_registrations": int(since["n"] or 0),
        "finance": {
            "revenue_total": int(totals["revenue_total"] or 0),
            "points_liability": int(totals["points_liability"] or 0),
            "period_days": period_days,
            "revenue_period": int(period["revenue"] or 0),
            "points_earned_period": int(period["points_earned"] or 0),
            "points_spent_period": int(period["points_spent"] or 0),
            "checks_period": int(period["checks"] or 0),
        },
        "weeks": weeks,
    }


async def phone_taken(phone: str) -> bool:
    return await _one("SELECT 1 FROM users WHERE phone = ?", normalize_phone(phone)) is not None


async def create_user(tg_id: int, phone: str, name: str, birthday: date) -> dict:
    async with _write_lock:
        while True:
            card = f"{secrets.randbelow(10**8):08d}"
            if card[0] != "0" and not await _one("SELECT 1 FROM users WHERE card_number = ?", card):
                break
        await _db().execute(
            "INSERT INTO users (tg_id, phone, name, birthday, card_number, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (tg_id, normalize_phone(phone), name, birthday.isoformat(), card, _now()),
        )
        await _db().commit()
    return await get_user(tg_id)


async def set_birthday(tg_id: int, birthday: date) -> None:
    async with _write_lock:
        await _db().execute(
            "UPDATE users SET birthday = ?, bday_notified = NULL WHERE tg_id = ?",
            (birthday.isoformat(), tg_id),
        )
        await _db().commit()


async def all_users() -> list[dict]:
    return await _all("SELECT * FROM users")


async def mark_bday_notified(tg_id: int, year: int) -> None:
    async with _write_lock:
        await _db().execute("UPDATE users SET bday_notified = ? WHERE tg_id = ?", (year, tg_id))
        await _db().commit()


async def history(user_id: int, limit: int = 50) -> list[dict]:
    return await _all(
        "SELECT t.id, t.type, t.amount, t.comment, t.created_at, p.check_amount, p.paid_amount, p.percent "
        "FROM transactions t LEFT JOIN purchases p ON p.id = t.purchase_id "
        "WHERE t.user_id = ? ORDER BY t.id DESC LIMIT ?",
        user_id, limit,
    )


# ---------- staff ----------

async def staff_role(tg_id: int) -> str | None:
    if tg_id in settings.admin_ids:
        return "admin"
    row = await _one("SELECT role FROM staff WHERE tg_id = ?", tg_id)
    return row["role"] if row else None


async def staff_row(tg_id: int) -> dict | None:
    if tg_id in settings.admin_ids:
        return {"tg_id": tg_id, "role": "admin", "added_by": None, "added_at": None}
    return await _one("SELECT * FROM staff WHERE tg_id = ?", tg_id)


async def add_staff(tg_id: int, role: str, added_by: int) -> None:
    if role == "admin" and not is_owner(added_by):
        raise LoyaltyError("Только владельцы могут назначать администраторов")
    async with _write_lock:
        await _db().execute(
            "INSERT INTO staff (tg_id, role, added_by, added_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(tg_id) DO UPDATE SET role = excluded.role",
            (tg_id, role, added_by, _now()),
        )
        await _db().commit()


async def remove_staff(tg_id: int, by: int) -> bool:
    if tg_id in settings.admin_ids:
        raise LoyaltyError("Владельцев из .env нельзя удалить через бота")
    row = await _one("SELECT role FROM staff WHERE tg_id = ?", tg_id)
    if not row:
        return False
    if row["role"] == "admin" and not is_owner(by):
        raise LoyaltyError("Снимать права администратора может только владелец")
    async with _write_lock:
        cur = await _db().execute("DELETE FROM staff WHERE tg_id = ?", (tg_id,))
        await _db().commit()
        return cur.rowcount > 0


async def list_staff() -> list[dict]:
    return await _all("SELECT * FROM staff ORDER BY added_at")


async def staff_recent(staff_id: int | None, limit: int = 20) -> list[dict]:
    where = "WHERE p.staff_id = ?" if staff_id is not None else ""
    args = (staff_id, limit) if staff_id is not None else (limit,)
    return await _all(
        "SELECT p.*, u.name, u.card_number FROM purchases p JOIN users u ON u.tg_id = p.user_id "
        f"{where} ORDER BY p.id DESC LIMIT ?",
        *args,
    )


# ---------- операции с баллами ----------

async def make_purchase(user_id: int, staff_id: int, check: int, want_points: int,
                        idempotency_key: str) -> tuple[dict, bool]:
    if check <= 0 or check > 1_000_000:
        raise LoyaltyError("Некорректная сумма чека")
    if want_points < 0:
        raise LoyaltyError("Некорректное количество баллов")

    async with _write_lock:
        existing = await _one("SELECT * FROM purchases WHERE idempotency_key = ?", idempotency_key)
        if existing:
            if int(existing["user_id"]) != int(user_id):
                raise LoyaltyError("Ключ операции уже использован для другого гостя")
            return existing, False

        user = await get_user(user_id)
        if not user:
            raise LoyaltyError("Гость не найден")

        visits = _visits(user)
        calc = rules.calc_purchase(
            check, user["balance"], want_points, visits,
            date.fromisoformat(user["birthday"]), today(),
        )
        if want_points > calc["spend"]:
            raise LoyaltyError(f"Можно списать не больше {calc['max_points']} баллов")

        now = _now()
        db = _db()
        try:
            cur = await db.execute(
                "INSERT INTO purchases (user_id, staff_id, check_amount, points_spent, paid_amount, "
                "percent, earned, idempotency_key, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, staff_id, check, calc["spend"], calc["paid"], calc["percent"],
                 calc["earned"], idempotency_key, now),
            )
            pid = cur.lastrowid
            if calc["spend"]:
                await db.execute(
                    "INSERT INTO transactions (user_id, type, amount, purchase_id, staff_id, created_at) "
                    "VALUES (?, 'spend', ?, ?, ?, ?)",
                    (user_id, -calc["spend"], pid, staff_id, now),
                )
            if calc["earned"]:
                await db.execute(
                    "INSERT INTO transactions (user_id, type, amount, purchase_id, staff_id, created_at) "
                    "VALUES (?, 'earn', ?, ?, ?, ?)",
                    (user_id, calc["earned"], pid, staff_id, now),
                )
            await db.execute(
                "UPDATE users SET balance = balance - ? + ?, total_spent = total_spent + ?, "
                "visits = visits + 1 WHERE tg_id = ?",
                (calc["spend"], calc["earned"], calc["paid"], user_id),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise

    return await _one("SELECT * FROM purchases WHERE id = ?", pid), True


async def cancel_purchase(purchase_id: int, staff_id: int) -> dict:
    async with _write_lock:
        p = await _one("SELECT * FROM purchases WHERE id = ?", purchase_id)
        if not p:
            raise LoyaltyError("Покупка не найдена")
        if p["canceled_at"]:
            raise LoyaltyError("Покупка уже отменена")
        user = await get_user(p["user_id"])
        if not user:
            raise LoyaltyError("Гость не найден")
        delta = p["points_spent"] - p["earned"]
        if user["balance"] + delta < 0:
            raise LoyaltyError(
                "Нельзя отменить: гость уже потратил начисленные за эту покупку баллы"
            )
        now = _now()
        db = _db()
        try:
            await db.execute(
                "UPDATE purchases SET canceled_at = ?, canceled_by = ? WHERE id = ?",
                (now, staff_id, purchase_id),
            )
            if delta:
                await db.execute(
                    "INSERT INTO transactions (user_id, type, amount, purchase_id, staff_id, comment, created_at) "
                    "VALUES (?, 'cancel', ?, ?, ?, 'Отмена покупки', ?)",
                    (p["user_id"], delta, purchase_id, staff_id, now),
                )
            await db.execute(
                "UPDATE users SET balance = balance + ?, total_spent = MAX(0, total_spent - ?), "
                "visits = MAX(0, visits - 1) WHERE tg_id = ?",
                (delta, p["paid_amount"], p["user_id"]),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
    return {**p, "balance_delta": delta}


async def adjust_balance(user_id: int, amount: int, staff_id: int, comment: str) -> int:
    if amount == 0:
        raise LoyaltyError("Сумма должна быть ненулевой")
    if abs(amount) > rules.MAX_ADJUST:
        raise LoyaltyError(f"Максимум за одну операцию: {rules.MAX_ADJUST} баллов")
    async with _write_lock:
        user = await get_user(user_id)
        if not user:
            raise LoyaltyError("Гость не найден")
        if user["balance"] + amount < 0:
            raise LoyaltyError(
                f"Недостаточно баллов. Сейчас {user['balance']}, списать можно не больше этой суммы"
            )
        db = _db()
        try:
            await db.execute(
                "INSERT INTO transactions (user_id, type, amount, staff_id, comment, created_at) "
                "VALUES (?, 'manual', ?, ?, ?, ?)",
                (user_id, amount, staff_id, comment or None, _now()),
            )
            await db.execute("UPDATE users SET balance = balance + ? WHERE tg_id = ?", (amount, user_id))
            await db.commit()
        except Exception:
            await db.rollback()
            raise
    user = await get_user(user_id)
    return user["balance"]
