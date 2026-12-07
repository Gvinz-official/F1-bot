"""Команды владельца: панель, статистика, рассылка, предложения, пользователи, монеты, бан.
Работают только для ADMIN_IDS и нигде не публикуются в меню бота."""
import html
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot import config
from bot.db import Database
from bot.services import broadcast
from bot.utils.telegram import safe_send

log = logging.getLogger(__name__)
router = Router()
MAX_GRANT = 100_000
BROADCAST_PAUSE = broadcast.PAUSE

_pending = {}      # admin_id -> текст рассылки, ждущий подтверждения


def is_admin(user_id):
    return user_id in config.ADMIN_IDS


router.message.filter(F.from_user.func(lambda u: is_admin(u.id)))
router.callback_query.filter(F.from_user.func(lambda u: is_admin(u.id)))


class AdminCb(CallbackData, prefix="adm"):
    action: str
    arg: str = ""


def _kb(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=AdminCb(action=a, arg=arg).pack()) for t, a, *rest in row for arg in [rest[0] if rest else ""]]
        for row in rows])


def panel_markup(s=None):
    fb = f"Предложения ({s['feedback_new']})" if s and s["feedback_new"] else "Предложения"
    return _kb([("Статистика", "stats"), (fb, "fb")], [("Пользователи", "users"), ("Журнал", "log")], [("Справка", "help")])


BACK = _kb([("‹ Панель", "panel")])

HELP = (
    "<b>Команды владельца</b>\n\n"
    "/admin: панель\n"
    "/stats: статистика\n"
    "/feedback: новые предложения\n"
    "/reply <i>id текст</i>: ответить автору предложения\n"
    "/broadcast <i>текст</i>: рассылка (сначала предпросмотр)\n"
    "/user <i>id или @имя</i>: карточка пользователя\n"
    "/grant <i>id или @имя сумма</i>: выдать монеты, минус забирает\n"
    "/ban и /unban <i>id или @имя</i>\n\n"
    "То же есть во вкладке «Админка» в профиле приложения."
)


def bar(part, total, width=10):
    filled = round(width * part / total) if total else 0
    return "█" * filled + "░" * (width - filled)


def stats_text(s):
    langs = sorted(s["langs"].items(), key=lambda kv: -kv[1])
    lang_lines = "\n".join(f"<code>{k.upper()}  {bar(v, s['users'])}  {v}</code>" for k, v in langs) or "-"
    week = [d["n"] for d in s.get("signups", [])][-7:]
    spark = "▁▂▃▄▅▆▇█"
    top = max(week) if week and max(week) else 1
    line = "".join(spark[min(7, round(7 * n / top))] if n else "▁" for n in week)
    return (
        "<b>Статистика</b>\n\n"
        f"Пользователей: <b>{s['users']}</b>\n"
        f"Новых: за сутки <b>{s['new_24h']}</b>, за неделю <b>{s['new_7d']}</b>  <code>{line}</code>\n"
        f"Активных: за сутки <b>{s['active_24h']}</b>, за неделю <b>{s['active_7d']}</b>\n"
        f"Уведомления включены: {s['notify_on']}, заблокировано: {s['banned']}\n\n"
        f"<b>Языки</b>\n{lang_lines}\n\n"
        f"Ставок: {s['bets']} (открытых {s['bets_open']}) · прогнозов сезона: {s['season_picks']} · лиг: {s['leagues']}\n"
        f"Предложений: {s['feedback']} (новых {s['feedback_new']})"
    )


def who(u):
    tag = f" @{html.escape(u['username'])}" if u.get("username") else ""
    return f"{html.escape(u.get('name') or '?')}{tag} (<code>{u['user_id'] if 'user_id' in u else u['id']}</code>)"


def user_card(u):
    return (
        f"<b>{html.escape(u['name'])}</b>"
        f"{' @' + html.escape(u['username']) if u.get('username') else ''}\n"
        f"ID <code>{u['id']}</code> · язык {u['lang']} · монет <b>{u['coins']}</b> · серия {u['streak']}\n"
        f"Уведомления: {'вкл' if u['notify'] else 'выкл'} · бан: {'да' if u['banned'] else 'нет'}\n"
        f"С нами с {str(u['created_at'])[:10]}, был(а) {str(u.get('last_seen') or '-')[:16]}"
    )


def user_actions(u):
    return _kb([("+100", "grant", f"{u['id']}:100"), ("+500", "grant", f"{u['id']}:500"), ("-100", "grant", f"{u['id']}:-100")],
               [("Разблокировать" if u["banned"] else "Заблокировать", "unban" if u["banned"] else "ban", str(u["id"]))],
               [("‹ Панель", "panel")])


async def feedback_text(db):
    rows = await db.list_feedback("new", 10)
    if not rows:
        return "Новых предложений нет.", BACK
    lines = ["<b>Новые предложения</b>"]
    for r in rows:
        lines.append(f"\n<b>#{r['id']}</b> от {who(r)}\n{html.escape(r['text'][:600])}")
    buttons = [[("Прочитано #" + str(r["id"]), "fbread", str(r["id"]))] for r in rows[:5]] + [[("‹ Панель", "panel")]]
    return "\n".join(lines)[:3900], _kb(*buttons)


async def users_text(db):
    new = await db.list_users("new", 5)
    rich = await db.list_users("coins", 5)
    fmt = lambda u: f"• {html.escape(u['name'])}{' @' + html.escape(u['username']) if u.get('username') else ''} <code>{u['id']}</code>"  # noqa: E731
    return ("<b>Новые</b>\n" + "\n".join(fmt(u) for u in new) + "\n\n<b>Больше всего монет</b>\n"
            + "\n".join(f"{fmt(u)} · {u['coins']}" for u in rich) + "\n\nКарточка: /user <i>id или @имя</i>")


async def _target(db, raw):
    return await db.find_user(raw) if raw else None


async def show(message, text, kb=None):
    """Правит текущее сообщение; если Telegram не даёт (то же содержимое), шлёт новое."""
    try:
        await message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        await message.answer(text, reply_markup=kb)


async def panel_text(db):
    s = await db.stats()
    return (f"<b>Панель владельца</b>\n\nПользователей <b>{s['users']}</b> · активных за сутки <b>{s['active_24h']}</b> · "
            f"новых за сутки <b>{s['new_24h']}</b>\nНовых предложений: <b>{s['feedback_new']}</b>"), panel_markup(s)


@router.message(Command("admin"))
async def admin_cmd(message: Message, db: Database):
    text, kb = await panel_text(db)
    await message.answer(text, reply_markup=kb)


@router.message(Command("stats"))
async def stats_cmd(message: Message, db: Database):
    s = await db.stats()
    s["signups"] = await db.signups_series(7)
    await message.answer(stats_text(s), reply_markup=BACK)


@router.message(Command("feedback"))
async def feedback_cmd(message: Message, db: Database):
    text, kb = await feedback_text(db)
    await message.answer(text, reply_markup=kb)


@router.message(Command("reply"))
async def reply_cmd(message: Message, command: CommandObject, bot: Bot, db: Database):
    parts = (command.args or "").split(None, 1)
    if len(parts) < 2 or not parts[0].isdigit():
        return await message.answer("Формат: /reply <i>id текст</i>")
    fb = await db.get_feedback(parts[0])
    if fb is None:
        return await message.answer("Предложение не найдено.")
    ok = await safe_send(bot, db, fb["user_id"], "💬 " + html.escape(parts[1]))
    if ok:
        await db.set_feedback_status(fb["id"], "read")
        await db.log_admin(message.from_user.id, "reply", fb["user_id"], parts[1][:200])
    await message.answer("Отправлено." if ok else "Не удалось: человек мог заблокировать бота.")


@router.message(Command("broadcast"))
async def broadcast_cmd(message: Message, command: CommandObject, db: Database):
    text = (command.args or "").strip()
    if not text:
        return await message.answer("Формат: /broadcast <i>текст</i>\nТекст можно оформлять тегами &lt;b&gt;, &lt;i&gt;, &lt;a&gt;.")
    if len(text) > 3500:
        return await message.answer("Слишком длинный текст (до 3500 символов).")
    try:  # предпросмотр ровно в том виде, как увидят люди; битая разметка выявится здесь
        await message.answer(text)
    except Exception as e:
        return await message.answer(f"Разметка не принята Telegram: {html.escape(str(e))[:300]}")
    _pending[message.from_user.id] = text
    n = len(await db.notify_users())
    await message.answer("Так увидят люди. Отправляем? (получат те, у кого включены уведомления)",
                         reply_markup=_kb([(f"Отправить {n} получателям", "bc_yes"), ("Отмена", "bc_no")]))


@router.message(Command("user"))
async def user_cmd(message: Message, command: CommandObject, db: Database):
    u = await _target(db, command.args)
    if not u:
        return await message.answer("Пользователь не найден. Формат: /user <i>id или @имя</i>")
    await message.answer(user_card(u), reply_markup=user_actions(u))


async def _grant(db, admin_id, target, amount):
    if amount == 0 or abs(amount) > MAX_GRANT:
        return f"Сумма от 1 до {MAX_GRANT}, минус забирает монеты."
    if not target:
        return "Пользователь не найден."
    coins = await db.grant_coins(target["id"], amount)
    await db.log_admin(admin_id, "grant", target["id"], str(amount))
    return f"Готово: у {html.escape(target['name'])} теперь {coins} монет."


@router.message(Command("grant"))
async def grant_cmd(message: Message, command: CommandObject, db: Database):
    parts = (command.args or "").split()
    try:
        amount = int(parts[1])
    except (IndexError, ValueError):
        return await message.answer("Формат: /grant <i>id или @имя сумма</i>")
    await message.answer(await _grant(db, message.from_user.id, await _target(db, parts[0]), amount))


async def _ban(db, admin_id, u, banned):
    if not u:
        return "Пользователь не найден."
    if is_admin(u["id"]):
        return "Владельца заблокировать нельзя."
    await db.set_banned(u["id"], banned)
    await db.log_admin(admin_id, "ban" if banned else "unban", u["id"])
    return f"{html.escape(u['name'])}: {'заблокирован' if banned else 'разблокирован'}."


@router.message(Command("ban"))
async def ban_cmd(message: Message, command: CommandObject, db: Database):
    await message.answer(await _ban(db, message.from_user.id, await _target(db, command.args), True))


@router.message(Command("unban"))
async def unban_cmd(message: Message, command: CommandObject, db: Database):
    await message.answer(await _ban(db, message.from_user.id, await _target(db, command.args), False))


LOG_NAMES = {"grant": "монеты", "ban": "бан", "unban": "разбан", "broadcast": "рассылка", "reply": "ответ", "feedback_read": "прочитано"}


@router.callback_query(AdminCb.filter())
async def admin_callback(callback: CallbackQuery, callback_data: AdminCb, bot: Bot, db: Database):
    act, arg, uid, msg = callback_data.action, callback_data.arg, callback.from_user.id, callback.message
    if act == "panel":
        text, kb = await panel_text(db)
        await show(msg, text, kb)
    elif act == "stats":
        s = await db.stats()
        s["signups"] = await db.signups_series(7)
        await show(msg, stats_text(s), BACK)
    elif act == "help":
        await show(msg, HELP, BACK)
    elif act == "fb":
        text, kb = await feedback_text(db)
        await show(msg, text, kb)
    elif act == "users":
        await show(msg, await users_text(db), BACK)
    elif act == "log":
        rows = await db.recent_admin_log(10)
        lines = [f"<code>{r['created_at'][5:16].replace('T', ' ')}</code> {LOG_NAMES.get(r['action'], r['action'])} "
                 f"{html.escape(r['target'] or '')} {html.escape((r['detail'] or '')[:50])}" for r in rows]
        await show(msg, "<b>Журнал действий</b>\n\n" + ("\n".join(lines) or "пусто"), BACK)
    elif act == "fbread":
        await db.set_feedback_status(arg, "read")
        text, kb = await feedback_text(db)
        await show(msg, text, kb)
    elif act == "grant":
        target_id, _, amount = arg.partition(":")
        u = await db.get_user(int(target_id)) if target_id.lstrip("-").isdigit() else None
        note = await _grant(db, uid, u, int(amount) if amount.lstrip("-").isdigit() else 0)
        await callback.answer(note[:180], show_alert=False)
        if u:
            await show(msg, user_card(await db.get_user(u["id"])), user_actions(await db.get_user(u["id"])))
        return
    elif act in ("ban", "unban"):
        u = await db.get_user(int(arg)) if arg.lstrip("-").isdigit() else None
        note = await _ban(db, uid, u, act == "ban")
        await callback.answer(note[:180], show_alert=False)
        if u:
            fresh = await db.get_user(u["id"])
            await show(msg, user_card(fresh), user_actions(fresh))
        return
    elif act == "bc_no":
        _pending.pop(uid, None)
        await show(msg, "Рассылка отменена.")
    elif act == "bc_yes":
        text = _pending.pop(uid, None)  # забираем сразу: двойное нажатие не запустит вторую рассылку
        if text is None:
            await show(msg, "Нет текста для рассылки. Начните с /broadcast.")
        else:
            async def send(user_id, body):
                return await safe_send(bot, db, user_id, body)

            async def report(note):
                await bot.send_message(uid, note)
            broadcast.start(send, db, uid, text, report, BROADCAST_PAUSE)
            await show(msg, "Рассылка запущена, пришлю итог.")
    await callback.answer()
