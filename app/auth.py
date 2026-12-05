import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from .config import settings

QR_TTL = 10 * 60


class AuthError(Exception):
    pass


def validate_init_data(init_data: str, max_age: int = 24 * 3600) -> dict:
    try:
        data = dict(parse_qsl(init_data, strict_parsing=True))
    except ValueError as e:
        raise AuthError("bad initData") from e
    received_hash = data.pop("hash", None)
    if not received_hash:
        raise AuthError("no hash")
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", settings.bot_token.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, received_hash):
        raise AuthError("bad signature")
    if time.time() - int(data.get("auth_date", 0)) > max_age:
        raise AuthError("expired")
    return json.loads(data["user"])


def _qr_sig(payload: str) -> str:
    key = hashlib.sha256(b"podsoznanie-qr:" + settings.bot_token.encode()).digest()
    return hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()[:20]


def make_qr_token(tg_id: int) -> tuple[str, int]:
    """QR живёт 10 минут: скрин чужой карты быстро становится бесполезным."""
    exp = int(time.time()) + QR_TTL
    payload = f"{tg_id}.{exp}"
    return f"PDZ1.{payload}.{_qr_sig(payload)}", exp


def parse_qr_token(token: str) -> int:
    parts = token.strip().split(".")
    if len(parts) != 4 or parts[0] != "PDZ1":
        raise AuthError("Это не карта Podsoznanie")
    _, tg_id, exp, sig = parts
    if not hmac.compare_digest(_qr_sig(f"{tg_id}.{exp}"), sig):
        raise AuthError("QR-код недействителен")
    if int(exp) < time.time():
        raise AuthError("QR-код устарел — попроси гостя обновить карту")
    return int(tg_id)
