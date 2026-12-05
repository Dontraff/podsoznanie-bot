import asyncio
import logging
import sys

import uvicorn
from aiogram import Dispatcher
from aiogram.exceptions import TelegramNetworkError, TelegramUnauthorizedError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo

from . import db
from .api import app
from .bot import birthday_notifier, router
from .config import settings
from .notify import get_bot

log = logging.getLogger("podsoznanie")


async def setup_bot_ui() -> None:
    bot = get_bot()
    await bot.set_my_commands([
        BotCommand(command="card", description="Моя карта"),
        BotCommand(command="help", description="Как работает кэшбэк"),
        BotCommand(command="start", description="Начать"),
    ])
    if settings.webapp_url:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="Карта", web_app=WebAppInfo(url=settings.webapp_url)),
        )


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not settings.bot_token:
        sys.exit("Заполни BOT_TOKEN в файле .env")
    if not settings.webapp_url.startswith("https://"):
        log.warning("WEBAPP_URL не задан или не https — кнопка карты в боте работать не будет")
    if not settings.socket and not settings.webapp_dist.exists():
        log.warning("webapp/dist не найден — собери мини-апп: cd webapp && npm run build")
    if settings.dev_user_id and settings.webapp_url.startswith("https://"):
        sys.exit(
            "DEV_USER_ID задан вместе с https WEBAPP_URL — это обход авторизации. "
            "Очисти DEV_USER_ID в .env на сервере перед запуском."
        )

    await db.init()
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    listen = {"uds": settings.socket} if settings.socket else {"host": settings.host, "port": settings.port}
    server = uvicorn.Server(uvicorn.Config(app, log_level="info", **listen))
    bot = get_bot()
    notifier: asyncio.Task | None = None
    try:
        try:
            me = await bot.get_me()
        except TelegramUnauthorizedError:
            sys.exit("BOT_TOKEN неверный — проверь токен в @BotFather")
        except TelegramNetworkError as e:
            sys.exit(f"Нет связи с api.telegram.org ({e}). Укажи TELEGRAM_PROXY в .env")
        log.info(
            "бот @%s запущен, мини-апп: %s%s",
            me.username,
            settings.webapp_url or "—",
            f", socket={settings.socket}" if settings.socket else "",
        )
        await setup_bot_ui()
        notifier = asyncio.create_task(birthday_notifier())
        await asyncio.gather(
            server.serve(),
            dp.start_polling(bot, handle_signals=False),
        )
    finally:
        if notifier:
            notifier.cancel()
        await bot.session.close()
        await db.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
