import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

import truststore
from dotenv import load_dotenv

# Системное хранилище сертификатов: иначе антивирусы/фильтры с подменой TLS ломают доступ к api.telegram.org
truststore.inject_into_ssl()

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _ids(raw: str) -> set[int]:
    return {int(x) for x in raw.replace(" ", "").split(",") if x}


@dataclass(frozen=True)
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    webapp_url: str = os.getenv("WEBAPP_URL", "").rstrip("/")
    admin_ids: set[int] = field(default_factory=lambda: _ids(os.getenv("ADMIN_IDS", "")))
    db_path: Path = BASE_DIR / os.getenv("DB_PATH", "data/loyalty.sqlite3")
    privacy_url: str = os.getenv("PRIVACY_URL", "")
    tz: ZoneInfo = ZoneInfo(os.getenv("TZ_NAME", "Europe/Moscow"))
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))
    # Unix-сокет вместо HOST:PORT — на хостинге запросы идут через PHP-прокси
    socket: str = os.getenv("SOCKET", "")
    telegram_proxy: str = os.getenv("TELEGRAM_PROXY", "")
    # Только для локальной разработки в браузере без Telegram. В проде оставить пустым.
    dev_user_id: int | None = int(os.getenv("DEV_USER_ID")) if os.getenv("DEV_USER_ID") else None
    webapp_dist: Path = BASE_DIR / "webapp" / "dist"


settings = Settings()
