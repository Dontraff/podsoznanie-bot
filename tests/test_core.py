import asyncio
import hashlib
import hmac
import json
import os
import tempfile
import time
from datetime import date
from urllib.parse import urlencode

os.environ["BOT_TOKEN"] = "123456:TEST"
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "t.sqlite3")

from app import auth, db, notify, rules  # noqa: E402


def test_personalize_name():
    assert notify.first_name("Анна Петрова") == "Анна"
    assert notify.first_name("") == "друг"
    assert notify.has_name_placeholder("{имя}! Привет")
    assert notify.personalize("{имя}! Ждём", "Иван Иванов") == "Иван! Ждём"
    assert notify.address_message("Ждём сегодня", "Анна Петрова") == "Анна!\n\nЖдём сегодня"
    assert notify.address_message("", "Иван") == "Иван!"
    assert notify.address_message("{имя}, ждём тебя", "Мария") == "Мария, ждём тебя"
    assert notify.address_message("Анна, уже тут", "Анна") == "Анна, уже тут"
    assert "&lt;" in notify.address_message("привет", "<script>")


def test_birthday_week_across_new_year():
    bd = date(1995, 12, 30)
    assert rules.birthday_window(bd, date(2027, 1, 2))
    assert not rules.birthday_window(bd, date(2027, 1, 3))
    assert rules.birthday_window(bd, date(2026, 12, 27))
    assert not rules.birthday_window(bd, date(2026, 12, 26))


def test_feb_29():
    bd = date(2000, 2, 29)
    assert rules.birthday_window(bd, date(2027, 2, 28))
    assert rules.birthday_window(bd, date(2027, 3, 3))
    assert not rules.birthday_window(bd, date(2027, 3, 4))


def test_tiers_and_calc():
    assert rules.tier_info(0).name == "Bronze"
    assert rules.tier_info(4).name == "Bronze"
    assert rules.tier_info(5).name == "Silver"
    assert rules.tier_info(14).to_next == 1
    assert rules.tier_info(15).name == "Gold"
    assert rules.tier_info(15).next_name is None
    assert rules.MAX_POINTS_SHARE == 0.15
    r = rules.calc_purchase(2000, 1000, 600, 15, date(1990, 6, 1), date(2026, 1, 10))
    assert r == {"check": 2000, "spend": 300, "paid": 1700, "percent": 5, "earned": 85, "max_points": 300}
    r = rules.calc_purchase(2000, 100, 600, 0, date(1990, 1, 10), date(2026, 1, 10))
    assert r["spend"] == 100 and r["percent"] == 10 and r["earned"] == 190


def test_init_data_signature():
    user = json.dumps({"id": 42, "first_name": "A"})
    data = {"auth_date": str(int(time.time())), "user": user, "query_id": "x"}
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", b"123456:TEST", hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    assert auth.validate_init_data(urlencode(data))["id"] == 42
    data["hash"] = "0" * 64
    try:
        auth.validate_init_data(urlencode(data))
        raise AssertionError
    except auth.AuthError:
        pass


def test_qr_token():
    token, _ = auth.make_qr_token(777)
    assert auth.parse_qr_token(token) == 777
    try:
        auth.parse_qr_token(token[:-1] + ("0" if token[-1] != "0" else "1"))
        raise AssertionError
    except auth.AuthError:
        pass


def test_purchase_flow():
    async def run():
        await db.init()
        u = await db.create_user(1, "+7 999 111-22-33", "Ali", date(1990, 6, 1))
        assert (await db.find_user(u["card_number"]))["tg_id"] == 1
        assert (await db.find_user("89991112233"))["tg_id"] == 1
        p, created = await db.make_purchase(1, 99, 2000, 0, "key-00000001")
        assert created and p["earned"] == 60  # Bronze 3%
        p2, created2 = await db.make_purchase(1, 99, 2000, 0, "key-00000001")
        assert not created2 and p2["id"] == p["id"]
        p3, _ = await db.make_purchase(1, 99, 100, 15, "key-00000002")
        assert p3["points_spent"] == 15 and p3["paid_amount"] == 85  # 15% лимит
        user = await db.get_user(1)
        assert user["balance"] == 60 - 15 + 2 and user["visits"] == 2
        assert user["total_spent"] == 2085
        try:
            await db.make_purchase(1, 99, 100, 16, "key-00000003")
            raise AssertionError("свыше 15% чека должно отклоняться")
        except db.LoyaltyError:
            pass
        try:
            await db.cancel_purchase(p["id"], 99)
            raise AssertionError
        except db.LoyaltyError:
            pass
        await db.cancel_purchase(p3["id"], 99)
        user = await db.get_user(1)
        assert user["balance"] == 60 and user["visits"] == 1
        await db.cancel_purchase(p["id"], 99)
        user = await db.get_user(1)
        assert user["balance"] == 0 and user["visits"] == 0
        assert user["total_spent"] == 0
        try:
            await db.adjust_balance(1, -1, 99, "x")
            raise AssertionError
        except db.LoyaltyError:
            pass
        hist = await db.history(1)
        assert [h["type"] for h in hist][0] == "cancel"

        await db.create_user(2, "+7 999 222-33-44", "New", date(1992, 1, 1))
        await db.make_purchase(1, 99, 1000, 0, "key-stats-001")
        await db.make_purchase(1, 99, 500, 0, "key-stats-v1")
        stats = await db.guest_base_stats(7)
        assert stats["guests_total"] == 2
        assert stats["by_visits"]["regular_from"] == 2
        assert stats["by_visits"]["new"] == 1  # user 2, 0 visits
        assert stats["by_visits"]["regular"] == 1  # user 1, 2 visits
        assert stats["never_visited"] == 1
        assert stats["finance"]["period_days"] == 7
        assert stats["finance"]["revenue_total"] > 0
        assert stats["finance"]["checks_period"] >= 2
        assert stats["finance"]["points_liability"] >= 0
        assert stats["weeks"] == []
        month = await db.guest_base_stats(30)
        assert month["finance"]["period_days"] == 30
        assert len(month["weeks"]) >= 4
        assert sum(w["checks"] for w in month["weeks"]) == month["finance"]["checks_period"]

        try:
            await db.make_purchase(2, 99, 100, 0, "key-stats-001")
            raise AssertionError("idempotency must bind to user_id")
        except db.LoyaltyError:
            pass

        await db.close()

    asyncio.run(run())


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
