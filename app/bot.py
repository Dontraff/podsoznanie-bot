import asyncio
import logging
import re
from datetime import date, datetime, timedelta

from aiogram import F, Router
from aiogram.enums import MessageOriginType
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
                           KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove)
from aiogram.utils.text_decorations import html_decoration

from . import db, notify, rules
from .config import settings
from .service import format_card, money, points_word, visits_word

log = logging.getLogger(__name__)
router = Router()

MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля",
          "августа", "сентября", "октября", "ноября", "декабря"]

PERKS = (
    "1️⃣ Кэшбэк <b>до 5%</b> с каждой покупки\n"
    "2️⃣ <b>10%</b> кэшбэка целую неделю в твой день рождения\n"
    "3️⃣ Оплачивай баллами <b>до 15%</b> чека в Podsoznanie"
)


class Reg(StatesGroup):
    consent = State()
    phone = State()
    name = State()
    birthday = State()
    confirm = State()


def human_date(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def parse_date(text: str) -> date | None:
    m = re.fullmatch(r"\s*(\d{1,2})[.\-/ ](\d{1,2})[.\-/ ](\d{4})\s*", text)
    if not m:
        return None
    try:
        return date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        return None


async def show_card(msg: Message, user: dict) -> None:
    await msg.answer(
        f"🌙 <b>{user['name']}</b>, твоя карта Podsoznanie\n"
        f"№ <code>{format_card(user['card_number'])}</code>\n"
        f"Баланс: <b>{user['balance']}</b> {points_word(user['balance'])}",
        reply_markup=notify.card_keyboard("💳 Открыть карту"),
    )


# ---------- регистрация ----------

@router.message(CommandStart())
async def start(msg: Message, state: FSMContext):
    await state.clear()
    user = await db.get_user(msg.from_user.id)
    if user:
        return await show_card(msg, user)

    policy = (f'<a href="{settings.privacy_url}">политикой обработки персональных данных</a>'
              if settings.privacy_url else "политикой обработки персональных данных")
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Согласен", callback_data="consent"),
    ]])
    await msg.answer(
        "Добро пожаловать в <b>Podsoznanie</b> 🌙\n\n"
        "Здесь живёт твоя карта лояльности:\n\n"
        f"{PERKS}\n\n"
        "Для регистрации понадобятся номер телефона, имя и дата рождения. "
        f"Нажимая «Согласен», ты подтверждаешь, что тебе есть 18 лет, и соглашаешься с {policy}.",
        reply_markup=kb,
        disable_web_page_preview=True,
    )
    await state.set_state(Reg.consent)


@router.callback_query(F.data == "consent")
async def consent(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    if await db.get_user(cb.from_user.id):
        return
    await cb.message.edit_reply_markup(reply_markup=None)
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Поделиться номером", request_contact=True)]],
        resize_keyboard=True, one_time_keyboard=True,
    )
    await cb.message.answer("Отлично! Нажми кнопку ниже, чтобы поделиться номером 👇", reply_markup=kb)
    await state.set_state(Reg.phone)


@router.message(Reg.consent)
async def consent_reminder(msg: Message):
    await msg.answer("Нажми «✅ Согласен» в сообщении выше, чтобы продолжить.")


@router.message(Reg.phone, F.contact)
async def got_phone(msg: Message, state: FSMContext):
    if msg.contact.user_id != msg.from_user.id:
        return await msg.answer("Нужен твой собственный номер — нажми кнопку «📱 Поделиться номером» 🙂")
    if await db.phone_taken(msg.contact.phone_number):
        await state.clear()
        return await msg.answer(
            "Этот номер уже привязан к другой карте. Обратись к администратору Podsoznanie.",
            reply_markup=ReplyKeyboardRemove(),
        )
    await state.update_data(phone=msg.contact.phone_number)
    first = (msg.from_user.first_name or "").strip()[:40]
    kb = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=first)]], resize_keyboard=True,
                             one_time_keyboard=True) if first else ReplyKeyboardRemove()
    await msg.answer("Как к тебе обращаться? Напиши имя или выбери кнопкой.", reply_markup=kb)
    await state.set_state(Reg.name)


@router.message(Reg.phone)
async def phone_reminder(msg: Message):
    await msg.answer("Нажми кнопку «📱 Поделиться номером» внизу экрана 👇")


@router.message(Reg.name, F.text)
async def got_name(msg: Message, state: FSMContext):
    name = " ".join(msg.text.split())[:40]
    if len(name) < 2 or not re.search(r"[A-Za-zА-Яа-яЁё]", name) or name.startswith("/"):
        return await msg.answer("Напиши, пожалуйста, своё имя 🙂")
    await state.update_data(name=name)
    await msg.answer(
        f"Приятно познакомиться, {name}!\n\n"
        "Теперь дата рождения в формате <b>ДД.ММ.ГГГГ</b> 🎂\n"
        "Например: 14.03.1998",
        reply_markup=ReplyKeyboardRemove(),
    )
    await state.set_state(Reg.birthday)


@router.message(Reg.birthday, F.text)
async def got_birthday(msg: Message, state: FSMContext):
    bd = parse_date(msg.text)
    today = db.today()
    if not bd or bd.year < 1920 or bd > today:
        return await msg.answer("Не получилось распознать дату. Пример: <b>14.03.1998</b>")
    if rules.age_on(bd, today) < rules.MIN_AGE:
        await state.clear()
        return await msg.answer("Карта Podsoznanie доступна только с 18 лет. Будем ждать тебя позже 🌙")
    await state.update_data(birthday=bd.isoformat())
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Всё верно", callback_data="bd_ok"),
        InlineKeyboardButton(text="✏️ Исправить", callback_data="bd_edit"),
    ]])
    await msg.answer(
        f"Твой день рождения — <b>{human_date(bd)}</b>?\n\n"
        "⚠️ Изменить дату после регистрации нельзя: по ней начисляется повышенный кэшбэк 10%.",
        reply_markup=kb,
    )
    await state.set_state(Reg.confirm)


@router.callback_query(Reg.confirm, F.data == "bd_edit")
async def bd_edit(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.message.answer("Хорошо, введи дату ещё раз в формате <b>ДД.ММ.ГГГГ</b>")
    await state.set_state(Reg.birthday)


@router.callback_query(Reg.confirm, F.data == "bd_ok")
async def bd_ok(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await cb.message.edit_reply_markup(reply_markup=None)
    data = await state.get_data()
    await state.clear()
    if await db.get_user(cb.from_user.id):
        return
    if await db.phone_taken(data["phone"]):
        return await cb.message.answer("Этот номер уже привязан к другой карте. Обратись к администратору.")
    user = await db.create_user(cb.from_user.id, data["phone"], data["name"],
                                date.fromisoformat(data["birthday"]))
    await cb.message.answer(
        f"✨ <b>Карта создана!</b>\n\n"
        f"№ <code>{format_card(user['card_number'])}</code>\n\n"
        f"{PERKS}\n\n"
        "Покажи QR-код с карты кальянщику при оплате — баллы начислятся автоматически.",
        reply_markup=notify.card_keyboard("💳 Открыть карту"),
    )


@router.message(Reg.confirm)
async def confirm_reminder(msg: Message):
    await msg.answer("Подтверди дату кнопкой в сообщении выше.")


# ---------- общие команды ----------

@router.message(Command("card"))
async def cmd_card(msg: Message):
    user = await db.get_user(msg.from_user.id)
    if not user:
        return await msg.answer("У тебя пока нет карты. Нажми /start, чтобы зарегистрироваться.")
    await show_card(msg, user)


@router.message(Command("help"))
async def cmd_help(msg: Message):
    tiers = "\n".join(f"• {n} — {p}% (от {t} {visits_word(t)})" for t, n, p in reversed(rules.TIERS))
    await msg.answer(
        f"<b>Как работает карта Podsoznanie</b>\n\n{PERKS}\n\n"
        f"<b>Уровни</b> (по числу визитов):\n{tiers}\n\n"
        f"🎂 Неделя дня рождения — за {rules.BIRTHDAY_DAYS_BEFORE} дня до и "
        f"{rules.BIRTHDAY_DAYS_AFTER} дня после, кэшбэк {rules.BIRTHDAY_PERCENT}%.\n"
        "1 балл = 1 ₽. Кэшбэк начисляется на сумму, оплаченную деньгами.\n\n"
        "/card — открыть карту",
        reply_markup=notify.card_keyboard(),
    )


@router.message(Command("myid"))
async def cmd_myid(msg: Message):
    await msg.answer(f"Твой Telegram ID: <code>{msg.from_user.id}</code>")


# ---------- администратор ----------

async def _require_admin(msg: Message) -> bool:
    if await db.staff_role(msg.from_user.id) != "admin":
        await msg.answer("Команда доступна только администратору.")
        return False
    return True


@router.message(Command("admin"))
async def cmd_admin(msg: Message):
    if not await _require_admin(msg):
        return
    lines = [
        "<b>Команды администратора</b>\n",
        "/addstaff <code>ID</code> — кальянщик",
        "/delstaff <code>ID</code> — снять с персонала",
        "/staff — список персонала",
        "/guest <code>карта|телефон|имя</code> — карточка гостя",
        "/addpoints <code>карта|телефон</code> <code>N</code> [комментарий]",
        "/subpoints <code>карта|телефон</code> <code>N</code> [комментарий]",
        "/adjust <code>карта|телефон</code> <code>±N</code> [комментарий]",
        "/setbday <code>карта|телефон</code> <code>ДД.ММ.ГГГГ</code>",
        "",
        "База гостей — вкладка «База» в мини-аппе.",
        "Отмена покупки — «Касса» в мини-аппе.",
        "/broadcast — текст всем гостям (имя подставится само)",
        "Или перешли пост из канала — в начале будет обращение по имени.",
        "ID сотрудника: /myid",
    ]
    if db.is_owner(msg.from_user.id):
        lines.insert(2, "/addadmin <code>ID</code> — администратор (только владельцы)")
    await msg.answer("\n".join(lines))


async def _add(msg: Message, command: CommandObject, role: str):
    if not await _require_admin(msg):
        return
    if not command.args or not command.args.strip().isdigit():
        return await msg.answer(f"Пример: /{command.command} 123456789")
    if role == "admin" and not db.is_owner(msg.from_user.id):
        return await msg.answer("Назначать администраторов могут только владельцы из ADMIN_IDS.")
    tg_id = int(command.args.strip())
    try:
        await db.add_staff(tg_id, role, msg.from_user.id)
    except db.LoyaltyError as e:
        return await msg.answer(str(e))
    await msg.answer(f"Готово: <code>{tg_id}</code> теперь {'администратор' if role == 'admin' else 'кальянщик'}.")
    txt = (
        "Тебе открыт доступ к админке Podsoznanie. Открой карту."
        if role == "admin"
        else "Тебе открыт доступ к кассе Podsoznanie. Открой карту → «Касса»."
    )
    await notify.send(tg_id, txt)


@router.message(Command("addstaff"))
async def cmd_addstaff(msg: Message, command: CommandObject):
    await _add(msg, command, "cashier")


@router.message(Command("addadmin"))
async def cmd_addadmin(msg: Message, command: CommandObject):
    await _add(msg, command, "admin")


@router.message(Command("delstaff"))
async def cmd_delstaff(msg: Message, command: CommandObject):
    if not await _require_admin(msg):
        return
    if not command.args or not command.args.strip().isdigit():
        return await msg.answer("Пример: /delstaff 123456789")
    try:
        ok = await db.remove_staff(int(command.args.strip()), msg.from_user.id)
    except db.LoyaltyError as e:
        return await msg.answer(str(e))
    await msg.answer("Удалён." if ok else "Такого сотрудника нет.")


@router.message(Command("staff"))
async def cmd_staff(msg: Message):
    if not await _require_admin(msg):
        return
    rows = await db.list_staff()
    lines = [f"• <code>{a}</code> — admin (.env)" for a in sorted(settings.admin_ids)]
    lines += [f"• <code>{r['tg_id']}</code> — {r['role']}" for r in rows]
    await msg.answer("<b>Персонал</b>\n" + ("\n".join(lines) or "пусто"))


@router.message(Command("guest"))
async def cmd_guest(msg: Message, command: CommandObject):
    if not await _require_admin(msg):
        return
    user = await db.find_user(command.args or "")
    if not user:
        return await msg.answer("Гость не найден. Укажи номер карты (8 цифр) или телефон.")
    bd = date.fromisoformat(user["birthday"])
    visits = int(user.get("visits") or 0)
    tier = rules.tier_info(visits)
    await msg.answer(
        f"<b>{user['name']}</b> · {user['phone']}\n"
        f"Карта: <code>{format_card(user['card_number'])}</code>\n"
        f"ДР: {human_date(bd)}\n"
        f"Уровень: {tier.name} ({tier.percent}%), визитов: <b>{visits}</b>\n"
        f"Покупок на {money(user['total_spent'])}\n"
        f"Баланс: <b>{user['balance']}</b>"
    )


async def _points_cmd(msg: Message, command: CommandObject, sign: int) -> None:
    if not await _require_admin(msg):
        return
    parts = (command.args or "").split(maxsplit=2)
    if len(parts) < 2 or not parts[1].isdigit():
        label = "addpoints" if sign > 0 else "subpoints"
        return await msg.answer(f"Пример: /{label} 12345678 200 подарок")
    amount = int(parts[1]) * sign
    if amount == 0:
        return await msg.answer("Укажи сумму больше нуля.")
    user = await db.find_user(parts[0])
    if not user:
        return await msg.answer("Гость не найден.")
    comment = parts[2] if len(parts) > 2 else ""
    if amount < 0 and not comment.strip():
        return await msg.answer("При списании добавь комментарий.")
    try:
        balance = await db.adjust_balance(user["tg_id"], amount, msg.from_user.id, comment)
    except db.LoyaltyError as e:
        return await msg.answer(str(e))
    await msg.answer(f"Готово. Баланс {user['name']}: <b>{balance}</b>")
    sign_s = "+" if amount > 0 else "−"
    await notify.send(
        user["tg_id"],
        f"{sign_s}{abs(amount)} {points_word(amount)}{' · ' + comment if comment else ''}\n"
        f"Баланс: <b>{balance}</b> {points_word(balance)}",
    )


@router.message(Command("addpoints"))
async def cmd_addpoints(msg: Message, command: CommandObject):
    await _points_cmd(msg, command, 1)


@router.message(Command("subpoints"))
async def cmd_subpoints(msg: Message, command: CommandObject):
    await _points_cmd(msg, command, -1)


@router.message(Command("adjust"))
async def cmd_adjust(msg: Message, command: CommandObject):
    if not await _require_admin(msg):
        return
    parts = (command.args or "").split(maxsplit=2)
    if len(parts) < 2 or not re.fullmatch(r"[+-]?\d+", parts[1]):
        return await msg.answer("Пример: /adjust 12345678 +200 подарок")
    user = await db.find_user(parts[0])
    if not user:
        return await msg.answer("Гость не найден.")
    amount = int(parts[1])
    comment = parts[2] if len(parts) > 2 else ""
    if amount < 0 and not comment.strip():
        return await msg.answer("При списании добавь комментарий.")
    try:
        balance = await db.adjust_balance(user["tg_id"], amount, msg.from_user.id, comment)
    except db.LoyaltyError as e:
        return await msg.answer(str(e))
    await msg.answer(f"Готово. Баланс {user['name']}: <b>{balance}</b>")
    sign = "+" if amount > 0 else "−"
    await notify.send(
        user["tg_id"],
        f"{sign}{abs(amount)} {points_word(amount)}{' · ' + comment if comment else ''}\n"
        f"Баланс: <b>{balance}</b> {points_word(balance)}",
    )


@router.message(Command("setbday"))
async def cmd_setbday(msg: Message, command: CommandObject):
    if not await _require_admin(msg):
        return
    parts = (command.args or "").split()
    bd = parse_date(parts[-1]) if len(parts) >= 2 else None
    if not bd:
        return await msg.answer("Пример: /setbday 12345678 14.03.1998")
    user = await db.find_user(" ".join(parts[:-1]))
    if not user:
        return await msg.answer("Гость не найден.")
    await db.set_birthday(user["tg_id"], bd)
    await msg.answer(f"Дата рождения {user['name']} изменена на {human_date(bd)}.")


# Ожидающие подтверждения рассылки: admin_tg_id -> payload
# payload: {"kind": "copy"|"text"|"caption", ...}
_pending_broadcast: dict[int, dict] = {}


class Broadcast(StatesGroup):
    body = State()


def _broadcast_kb(n: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=f"✅ Отправить {n} гостям", callback_data="bcast:ok"),
        InlineKeyboardButton(text="Отмена", callback_data="bcast:no"),
    ]])


def _preview_name(users: list[dict]) -> str:
    return notify.first_name(users[0].get("name") if users else None)


@router.message(Command("broadcast"))
async def cmd_broadcast(msg: Message, command: CommandObject, state: FSMContext):
    if msg.chat.type != "private":
        return
    if not await _require_admin(msg):
        return
    text = (command.args or "").strip()
    if text:
        await _queue_text_broadcast(msg, html_escape_keep_placeholder(text))
        return
    await state.set_state(Broadcast.body)
    await msg.answer(
        "Пришли текст рассылки.\n"
        "В начале каждому уйдёт обращение по имени из карты: <b>Анна!</b> и ваш текст.\n"
        "Если нужно имя в середине — напиши <code>{имя}</code> сами, тогда сверху дублировать не будем.\n\n"
        "Отмена: /cancel",
    )


@router.message(Command("cancel"))
async def cmd_cancel_broadcast(msg: Message, state: FSMContext):
    if await state.get_state() != Broadcast.body.state:
        return
    await state.clear()
    await msg.answer("Рассылка отменена.")


@router.message(Broadcast.body, F.text)
async def broadcast_body(msg: Message, state: FSMContext):
    if not await _require_admin(msg):
        await state.clear()
        return
    await state.clear()
    template = msg.html_text or html_escape_keep_placeholder(msg.text or "")
    await _queue_text_broadcast(msg, template)


async def _queue_text_broadcast(msg: Message, template: str) -> None:
    users = await db.all_users()
    if not users:
        return await msg.answer("В базе пока нет зарегистрированных гостей.")
    if not template.strip():
        return await msg.answer("Пустой текст — напиши сообщение для рассылки.")

    _pending_broadcast[msg.from_user.id] = {"kind": "text", "template": template, "users": users}
    sample = notify.address_message(template, _preview_name(users))
    await msg.answer(
        f"Текстовая рассылка <b>{len(users)}</b> гостям.\n"
        f"Превью для «{_preview_name(users)}»:\n\n{sample}\n\n"
        "Подтверди отправку.",
        reply_markup=_broadcast_kb(len(users)),
    )


def html_escape_keep_placeholder(text: str) -> str:
    import html as html_lib

    tokens: list[str] = []

    def _protect(m: re.Match[str]) -> str:
        tokens.append("{имя}")
        return f"\0PH{len(tokens) - 1}\0"

    protected = notify._NAME_PLACEHOLDER.sub(_protect, text)
    escaped = html_lib.escape(protected)
    for i, tok in enumerate(tokens):
        escaped = escaped.replace(f"\0PH{i}\0", tok)
    return escaped


@router.message(F.forward_origin)
async def admin_channel_broadcast(msg: Message):
    if msg.chat.type != "private":
        return
    if await db.staff_role(msg.from_user.id) != "admin":
        return
    origin = msg.forward_origin
    if not origin or origin.type != MessageOriginType.CHANNEL:
        return await msg.answer("Рассылка: перешли в бота <b>пост из канала</b> (не чат и не личку).")
    users = await db.all_users()
    if not users:
        return await msg.answer("В базе пока нет зарегистрированных гостей.")

    text = msg.html_text or msg.text
    caption = ""
    if msg.caption:
        caption = html_decoration.unparse(msg.caption, msg.caption_entities or [])

    # Текст без медиа → send_message с «Имя!» + текст
    # Медиа → copy + подпись «Имя!» (+ исходная подпись)
    if text and not (msg.photo or msg.video or msg.animation or msg.document or msg.audio or msg.voice):
        _pending_broadcast[msg.from_user.id] = {"kind": "text", "template": text, "users": users}
        sample = notify.address_message(text, _preview_name(users))
        kind_hint = "текст"
    else:
        _pending_broadcast[msg.from_user.id] = {
            "kind": "caption",
            "from_chat_id": msg.chat.id,
            "message_id": msg.message_id,
            "caption": caption or text or "",
            "users": users,
        }
        sample = notify.address_message(caption or text or "", _preview_name(users))
        kind_hint = "пост с медиа"

    await msg.answer(
        f"Рассылка ({kind_hint}) <b>{len(users)}</b> гостям.\n"
        f"Каждому в начале будет имя из карты.\n"
        f"Превью для «{_preview_name(users)}»:\n\n{sample}\n\n"
        "Подтверди отправку — отменить массовую рассылку после старта нельзя.",
        reply_markup=_broadcast_kb(len(users)),
    )


@router.callback_query(F.data.in_({"bcast:ok", "bcast:no"}))
async def admin_broadcast_confirm(cq: CallbackQuery):
    if await db.staff_role(cq.from_user.id) != "admin":
        return await cq.answer("Нет доступа", show_alert=True)
    pending = _pending_broadcast.pop(cq.from_user.id, None)
    if cq.data == "bcast:no":
        await cq.message.edit_text("Рассылка отменена.")
        return await cq.answer()
    if not pending:
        await cq.message.edit_text("Нечего отправлять — перешли пост или /broadcast ещё раз.")
        return await cq.answer()
    users = pending["users"]
    await cq.message.edit_text(f"📣 Рассылка: <b>{len(users)}</b> получателей…")
    await cq.answer()
    kind = pending["kind"]
    if kind == "text":
        ok, fail = await notify.broadcast_text(pending["template"], users)
    else:
        ok, fail = await notify.broadcast_copy_caption(
            pending["from_chat_id"], pending["message_id"], pending["caption"], users,
        )
    await cq.message.edit_text(
        f"📣 Готово.\nДоставлено: <b>{ok}</b>\n"
        f"Не доставлено: <b>{fail}</b> (бот заблокирован или аккаунт недоступен)."
    )


# ---------- напоминание о неделе ДР ----------

async def birthday_notifier() -> None:
    while True:
        try:
            now = datetime.now(settings.tz)
            if now.hour >= 12:
                tomorrow = now.date() + timedelta(days=1)
                for user in await db.all_users():
                    bd = date.fromisoformat(user["birthday"])
                    start = rules.next_birthday_window_start(bd, now.date())
                    if start == tomorrow and user["bday_notified"] != start.year:
                        await notify.send(
                            user["tg_id"],
                            f"🎂 {user['name']}, с завтрашнего дня целую неделю твой кэшбэк — "
                            f"<b>{rules.BIRTHDAY_PERCENT}%</b>!\nЖдём тебя в Podsoznanie 🌙",
                        )
                        await db.mark_bday_notified(user["tg_id"], start.year)
                        await asyncio.sleep(0.05)
        except Exception:
            log.exception("birthday_notifier")
        await asyncio.sleep(30 * 60)
