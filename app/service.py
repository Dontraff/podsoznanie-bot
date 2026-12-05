from datetime import date

from . import db, rules


def format_card(card: str) -> str:
    return f"{card[:4]} {card[4:]}"


def plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def points_word(n: int) -> str:
    return plural(n, "балл", "балла", "баллов")


def visits_word(n: int) -> str:
    return plural(n, "посещение", "посещения", "посещений")


def money(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " ₽"


def birthday_state(bd: date, today: date) -> dict:
    window = rules.birthday_window(bd, today)
    if window:
        start, end = window
        return {
            "active": True,
            "days_left": (end - today).days + 1,
            "start": start.isoformat(),
            "end": end.isoformat(),
        }
    start = rules.next_birthday_window_start(bd, today)
    return {"active": False, "days_until": (start - today).days, "start": start.isoformat()}


def card_view(user: dict) -> dict:
    today = db.today()
    bd = date.fromisoformat(user["birthday"])
    visits = int(user.get("visits") or 0)
    tier = rules.tier_info(visits)
    return {
        "tg_id": user["tg_id"],
        "name": user["name"],
        "card_number": format_card(user["card_number"]),
        "balance": user["balance"],
        "visits": visits,
        "total_spent": user["total_spent"],
        "percent_now": rules.cashback_percent(visits, bd, today),
        "tier": {
            "name": tier.name,
            "percent": tier.percent,
            "next_name": tier.next_name,
            "next_percent": tier.next_percent,
            "to_next": tier.to_next,
            "progress": round(tier.progress, 4),
        },
        "birthday": birthday_state(bd, today),
        "birthday_date": bd.strftime("%d.%m"),
        "created_at": user["created_at"],
        "phone": user["phone"],
    }


def guest_summary(user: dict) -> dict:
    """Краткая строка для списка базы (без полного телефона)."""
    view = card_view(user)
    phone = user["phone"]
    view.pop("phone", None)
    view["phone_masked"] = phone[:5] + " ••• " + phone[-4:]
    return view


def guest_view_for_staff(user: dict) -> dict:
    """Карточка для кассы: без полного телефона (только маска)."""
    view = card_view(user)
    phone = user["phone"]
    view.pop("phone", None)
    view["phone_masked"] = phone[:5] + " ••• " + phone[-4:]
    return view


def history_view(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        if r["type"] == "earn":
            title = f"Кэшбэк {r['percent']}%"
            subtitle = f"Чек {money(r['check_amount'])}"
        elif r["type"] == "spend":
            title = "Оплата баллами"
            subtitle = f"Чек {money(r['check_amount'])}"
        elif r["type"] == "cancel":
            title = "Отмена покупки"
            subtitle = f"Чек {money(r['check_amount'])}" if r["check_amount"] else ""
        else:
            title = "Начисление" if r["amount"] > 0 else "Списание"
            subtitle = r["comment"] or "Корректировка"
        out.append({
            "id": r["id"],
            "type": r["type"],
            "amount": r["amount"],
            "title": title,
            "subtitle": subtitle,
            "created_at": r["created_at"],
        })
    return out
