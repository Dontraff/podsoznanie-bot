import asyncio
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db, notify, rules
from .auth import AuthError, make_qr_token, parse_qr_token, validate_init_data
from .config import settings
from .service import card_view, guest_summary, guest_view_for_staff, history_view

@asynccontextmanager
async def lifespan(_: FastAPI):
    await db.init()
    yield


app = FastAPI(title="Podsoznanie Loyalty", docs_url=None, redoc_url=None, lifespan=lifespan)


@app.exception_handler(db.LoyaltyError)
async def loyalty_error(_, exc: db.LoyaltyError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


class Caller(BaseModel):
    tg_id: int
    first_name: str = ""


async def caller(authorization: str | None = Header(default=None)) -> Caller:
    if authorization and authorization.startswith("tma "):
        try:
            u = validate_init_data(authorization[4:])
        except AuthError as e:
            raise HTTPException(401, f"Telegram auth failed: {e}")
        return Caller(tg_id=u["id"], first_name=u.get("first_name", ""))
    # DEV_USER_ID — только локально (не https WEBAPP_URL). В проде bypass отключён.
    if settings.dev_user_id and not settings.webapp_url.startswith("https://"):
        return Caller(tg_id=settings.dev_user_id, first_name="Dev")
    raise HTTPException(401, "Открой карту через Telegram")


async def staff(c: Caller = Depends(caller)) -> tuple[Caller, str]:
    role = await db.staff_role(c.tg_id)
    if not role:
        raise HTTPException(403, "Доступ только для персонала")
    return c, role


@app.get("/api/health")
async def health():
    return {"ok": True}


async def require_admin(c: Caller = Depends(caller)) -> Caller:
    if await db.staff_role(c.tg_id) != "admin":
        raise HTTPException(403, "Доступ только администратору")
    return c


# ---------- гость ----------

@app.get("/api/me")
async def me(c: Caller = Depends(caller)):
    user = await db.get_user(c.tg_id)
    role = await db.staff_role(c.tg_id)
    if not user:
        return {"user": None, "staff_role": role, "history": [], "qr": None}
    token, exp = make_qr_token(c.tg_id)
    return {
        "user": card_view(user),
        "staff_role": role,
        "is_owner": db.is_owner(c.tg_id),
        "history": history_view(await db.history(c.tg_id)),
        "qr": {"token": token, "exp": exp},
        "rules": {
            "tiers": [{"name": n, "visits_from": t, "percent": p} for t, n, p in reversed(rules.TIERS)],
            "birthday_percent": rules.BIRTHDAY_PERCENT,
            "birthday_days": rules.BIRTHDAY_DAYS_BEFORE + rules.BIRTHDAY_DAYS_AFTER + 1,
            "max_points_share": rules.MAX_POINTS_SHARE,
        },
    }


@app.get("/api/me/qr")
async def me_qr(c: Caller = Depends(caller)):
    if not await db.get_user(c.tg_id):
        raise HTTPException(404, "Карта не найдена")
    token, exp = make_qr_token(c.tg_id)
    return {"token": token, "exp": exp}


# ---------- персонал ----------

class LookupIn(BaseModel):
    qr: str | None = None
    query: str | None = None


class PurchaseIn(BaseModel):
    user_id: int
    check: int = Field(gt=0, le=1_000_000)
    points: int = Field(ge=0, default=0)
    key: str | None = Field(default=None, min_length=8, max_length=64)


class CancelIn(BaseModel):
    purchase_id: int


class AdjustIn(BaseModel):
    user_id: int
    amount: int = Field(..., ge=-rules.MAX_ADJUST, le=rules.MAX_ADJUST)
    comment: str = Field(default="", max_length=200)


@app.post("/api/staff/lookup")
async def staff_lookup(body: LookupIn, s=Depends(staff)):
    user = None
    if body.qr:
        try:
            user = await db.get_user(parse_qr_token(body.qr))
        except AuthError as e:
            raise HTTPException(400, str(e))
    elif body.query:
        user = await db.find_user(body.query)
    if not user:
        raise HTTPException(404, "Гость не найден")
    return guest_view_for_staff(user)


@app.post("/api/staff/preview")
async def staff_preview(body: PurchaseIn, s=Depends(staff)):
    user = await db.get_user(body.user_id)
    if not user:
        raise HTTPException(404, "Гость не найден")
    return rules.calc_purchase(
        body.check, user["balance"], body.points, int(user.get("visits") or 0),
        date.fromisoformat(user["birthday"]), db.today(),
    )


@app.post("/api/staff/purchase")
async def staff_purchase(body: PurchaseIn, s=Depends(staff)):
    c, _ = s
    if not body.key:
        raise HTTPException(400, "Нужен ключ операции")
    purchase, created = await db.make_purchase(body.user_id, c.tg_id, body.check, body.points, body.key)
    user = await db.get_user(body.user_id)
    if created:
        asyncio.create_task(notify.purchase_done(body.user_id, purchase, user["balance"]))
    return {"purchase": purchase, "balance": user["balance"], "created": created}


@app.get("/api/staff/recent")
async def staff_recent(s=Depends(staff)):
    c, role = s
    return await db.staff_recent(None if role == "admin" else c.tg_id)


@app.post("/api/staff/cancel")
async def staff_cancel(body: CancelIn, s=Depends(staff)):
    c, role = s
    if role != "admin":
        raise HTTPException(403, "Отменять покупки может только администратор")
    p = await db.cancel_purchase(body.purchase_id, c.tg_id)
    user = await db.get_user(p["user_id"])
    asyncio.create_task(notify.send(
        p["user_id"],
        f"Покупка на {p['check_amount']} ₽ отменена администратором.\nБаланс: <b>{user['balance']}</b>",
    ))
    return {"ok": True, "balance": user["balance"]}


# ---------- админ: база гостей ----------

@app.get("/api/admin/stats")
async def admin_stats(
    c: Caller = Depends(require_admin),
    days: int = Query(default=db.STATS_PERIOD_DAYS, ge=1, le=365),
):
    return await db.guest_base_stats(days)


@app.get("/api/admin/guests")
async def admin_guests(
    c: Caller = Depends(require_admin),
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    rows = await db.list_guests(q, limit, offset)
    return {"items": [guest_summary(u) for u in rows], "limit": limit, "offset": offset}


@app.get("/api/admin/guests/{tg_id}")
async def admin_guest(tg_id: int, c: Caller = Depends(require_admin)):
    user = await db.get_user(tg_id)
    if not user:
        raise HTTPException(404, "Гость не найден")
    return {
        "guest": card_view(user),
        "history": history_view(await db.history(tg_id, 10)),
    }


@app.post("/api/admin/adjust")
async def admin_adjust(body: AdjustIn, c: Caller = Depends(require_admin)):
    if body.amount < 0 and not body.comment.strip():
        raise HTTPException(400, "При списании нужен комментарий")
    try:
        balance = await db.adjust_balance(body.user_id, body.amount, c.tg_id, body.comment.strip())
    except db.LoyaltyError as e:
        raise HTTPException(400, str(e)) from e
    sign = "+" if body.amount > 0 else "−"
    asyncio.create_task(notify.send(
        body.user_id,
        f"{sign}{abs(body.amount)} баллов"
        f"{(' · ' + body.comment.strip()) if body.comment.strip() else ''}\n"
        f"Баланс: <b>{balance}</b>",
    ))
    return {"balance": balance}


@app.middleware("http")
async def no_cache_html(request, call_next):
    response = await call_next(request)
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-cache"
    return response


if settings.webapp_dist.exists():
    app.mount("/", StaticFiles(directory=settings.webapp_dist, html=True), name="webapp")
