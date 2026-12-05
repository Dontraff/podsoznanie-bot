from dataclasses import dataclass
from datetime import date, timedelta

# (порог визитов, название, процент кэшбэка) — от старшего к младшему
TIERS = [
    (15, "Gold", 5),
    (5, "Silver", 4),
    (0, "Bronze", 3),
]
BIRTHDAY_PERCENT = 10
BIRTHDAY_DAYS_BEFORE = 3
BIRTHDAY_DAYS_AFTER = 3
MAX_POINTS_SHARE = 0.15
MIN_AGE = 18
MAX_ADJUST = 100_000


@dataclass
class TierInfo:
    name: str
    percent: int
    next_name: str | None
    next_percent: int | None
    to_next: int  # сколько визитов до следующего уровня
    progress: float


def tier_info(visits: int) -> TierInfo:
    visits = max(0, visits)
    asc = list(reversed(TIERS))
    for i, (threshold, name, pct) in enumerate(asc):
        nxt = asc[i + 1] if i + 1 < len(asc) else None
        if nxt is None or visits < nxt[0]:
            if nxt is None:
                return TierInfo(name, pct, None, None, 0, 1.0)
            span = nxt[0] - threshold
            return TierInfo(
                name, pct, nxt[1], nxt[2],
                to_next=nxt[0] - visits,
                progress=(visits - threshold) / span if span else 1.0,
            )
    raise AssertionError("unreachable")


def _bday_in_year(bd: date, year: int) -> date:
    try:
        return bd.replace(year=year)
    except ValueError:
        return date(year, 2, 28)


def birthday_window(bd: date, today: date) -> tuple[date, date] | None:
    for y in (today.year - 1, today.year, today.year + 1):
        d = _bday_in_year(bd, y)
        start = d - timedelta(days=BIRTHDAY_DAYS_BEFORE)
        end = d + timedelta(days=BIRTHDAY_DAYS_AFTER)
        if start <= today <= end:
            return start, end
    return None


def next_birthday_window_start(bd: date, today: date) -> date:
    for y in (today.year, today.year + 1, today.year + 2):
        start = _bday_in_year(bd, y) - timedelta(days=BIRTHDAY_DAYS_BEFORE)
        if start > today:
            return start
    raise AssertionError("unreachable")


def cashback_percent(visits: int, bd: date, today: date) -> int:
    if birthday_window(bd, today):
        return BIRTHDAY_PERCENT
    return tier_info(visits).percent


def max_points_for(check: int, balance: int) -> int:
    return max(0, min(balance, int(check * MAX_POINTS_SHARE)))


def calc_purchase(check: int, balance: int, want_points: int, visits: int,
                  bd: date, today: date) -> dict:
    spend = max(0, min(want_points, max_points_for(check, balance)))
    paid = check - spend
    pct = cashback_percent(visits, bd, today)
    earned = paid * pct // 100
    return {
        "check": check,
        "spend": spend,
        "paid": paid,
        "percent": pct,
        "earned": earned,
        "max_points": max_points_for(check, balance),
    }


def age_on(bd: date, today: date) -> int:
    return today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
