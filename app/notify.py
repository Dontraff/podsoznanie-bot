import asyncio
import html
import logging
import re

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from .config import settings
from .service import points_word

log = logging.getLogger(__name__)

_bot: Bot | None = None

# {имя} / {Имя} / {name} → первое слово из имени в карте
_NAME_PLACEHOLDER = re.compile(r"\{(?:имя|name)\}", re.IGNORECASE)


def has_name_placeholder(text: str | None) -> bool:
    return bool(text and _NAME_PLACEHOLDER.search(text))


def first_name(full: str | None) -> str:
    part = (full or "").strip().split()
    return part[0] if part else "друг"


def personalize(template: str, full_name: str | None, *, escape: bool = True) -> str:
    name = first_name(full_name)
    if escape:
        name = html.escape(name)
    return _NAME_PLACEHOLDER.sub(name, template)


def address_message(body: str | None, full_name: str | None) -> str:
    """HTML-текст рассылки: всегда обращение по имени.

    «Анна!» + пустая строка + текст поста.
    Если в тексте уже есть {имя} — только подстановка, без второго обращения сверху.
    """
    body = (body or "").strip()
    name = first_name(full_name)
    safe = html.escape(name)
    if has_name_placeholder(body):
        return personalize(body, full_name)
    if not body:
        return f"{safe}!"
    # уже начинается с этого имени — не дублируем
    plain = re.sub(r"<[^>]+>", "", body).lstrip()
    if plain.lower().startswith(name.lower()):
        return body
    return f"{safe}!\n\n{body}"


def get_bot() -> Bot:
    global _bot
    if _bot is None:
        session = AiohttpSession(proxy=settings.telegram_proxy) if settings.telegram_proxy else None
        _bot = Bot(settings.bot_token, session=session,
                   default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    return _bot


def card_keyboard(text: str = "💳 Моя карта") -> InlineKeyboardMarkup | None:
    if not settings.webapp_url:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=text, web_app=WebAppInfo(url=settings.webapp_url)),
    ]])


async def send(chat_id: int, text: str, with_card: bool = True) -> None:
    try:
        await get_bot().send_message(chat_id, text, reply_markup=card_keyboard() if with_card else None)
    except Exception:
        log.exception("не удалось отправить сообщение %s", chat_id)


async def _send_one(factory) -> bool:
    """factory() → awaitable. True = доставлено."""
    try:
        await factory()
        return True
    except TelegramRetryAfter as e:
        await asyncio.sleep(e.retry_after + 0.5)
        try:
            await factory()
            return True
        except TelegramForbiddenError:
            return False
        except Exception:
            log.exception("broadcast retry failed")
            return False
    except TelegramForbiddenError:
        return False
    except Exception:
        log.exception("broadcast failed")
        return False


async def broadcast_copy(from_chat_id: int, message_id: int, recipients: list[int]) -> tuple[int, int]:
    """Копирует сообщение всем получателям. Возвращает (доставлено, не доставлено)."""
    bot = get_bot()
    ok = fail = 0
    for chat_id in recipients:
        delivered = await _send_one(lambda c=chat_id: bot.copy_message(c, from_chat_id, message_id))
        if delivered:
            ok += 1
        else:
            fail += 1
        await asyncio.sleep(0.05)
    return ok, fail


async def broadcast_text(template_html: str, users: list[dict]) -> tuple[int, int]:
    """Текстовая рассылка: к каждому — обращение по имени + текст."""
    bot = get_bot()
    ok = fail = 0
    for user in users:
        text = address_message(template_html, user.get("name"))
        uid = user["tg_id"]
        delivered = await _send_one(
            lambda t=text, c=uid: bot.send_message(c, t, reply_markup=card_keyboard()),
        )
        if delivered:
            ok += 1
        else:
            fail += 1
        await asyncio.sleep(0.05)
    return ok, fail


async def broadcast_copy_caption(
    from_chat_id: int,
    message_id: int,
    caption_template: str,
    users: list[dict],
) -> tuple[int, int]:
    """Копирует медиа-пост; подпись всегда с обращением по имени."""
    bot = get_bot()
    ok = fail = 0
    for user in users:
        caption = address_message(caption_template, user.get("name"))
        uid = user["tg_id"]
        delivered = await _send_one(
            lambda cap=caption, c=uid: bot.copy_message(
                c, from_chat_id, message_id, caption=cap, parse_mode=ParseMode.HTML,
            ),
        )
        if delivered:
            ok += 1
        else:
            fail += 1
        await asyncio.sleep(0.05)
    return ok, fail


async def purchase_done(user_id: int, purchase: dict, balance: int) -> None:
    lines = []
    if purchase["earned"]:
        lines.append(f"<b>+{purchase['earned']} {points_word(purchase['earned'])}</b> 🎉 "
                     f"(кэшбэк {purchase['percent']}%)")
    if purchase["points_spent"]:
        lines.append(f"Оплачено баллами: <b>−{purchase['points_spent']}</b>")
    lines.append(f"Баланс: <b>{balance}</b> {points_word(balance)}")
    lines.append("\nСпасибо, что выбираешь Podsoznanie 🌙")
    await send(user_id, "\n".join(lines))
