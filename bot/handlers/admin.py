"""Команды владельца: статистика, рассылка, предложения, монеты, бан. Работают только для ADMIN_IDS.
Команды нигде не публикуются в меню бота."""
import asyncio
import html
import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot import config
from bot.db import Database
from bot.utils.telegram import safe_send

log = logging.getLogger(__name__)
router = Router()
MAX_GRANT = 100_000
BROADCAST_PAUSE = 0.06  # ~16 сообщений в секунду: с запасом под лимит Telegram (30)

_pending = {}      # admin_id -> текст рассылки, ждущий подтверждения
_tasks = set()     # ссылки на фоновые рассылки, чтобы их не убрал сборщик мусора


def is_admin(user_id):
    return user_id in config.ADMIN_IDS


router.message.filter(F.from_user.func(lambda u: is_admin(u.id)))
router.callback_query.filter(F.from_user.func(lambda u: is_admin(u.id)))


class AdminCb(CallbackData, prefix="adm"):
    action: str
    arg: str = ""


def panel_markup():
    row = lambda *b: [InlineKeyboardButton(text=t, callback_data=AdminCb(action=a).pack()) for t, a in b]
    return InlineKeyboardMarkup(inline_keyboard=[
        row(("Статистика", "stats"), ("Предложения", "fb")),
        row(("Журнал действий", "log"), ("Справка", "help")),
    ])


HELP = (
    "<b>Команды владельца</b>\n"
    "/stats: статистика\n"
    "/feedback: новые предложения\n"
    "/reply <i>id текст</i>: ответить автору предложения\n"
    "/broadcast <i>текст</i>: рассылка всем (сначала предпросмотр)\n"
    "/user <i>id или @имя</i>: карточка пользователя\n"
    "/grant <i>id или @имя сумма</i>: выдать монеты (минус забирает)\n"
    "/ban <i>id или @имя</i>, /unban <i>id или @имя</i>"
)


def stats_text(s):
    langs = ", ".join(f"{k.upper()} {v}" for k, v in sorted(s["langs"].items(), key=lambda kv: -kv[1])) or "-"
    return (
        "<b>Статистика</b>\n"
        f"Пользователей: <b>{s['users']}</b> (новых за сутки {s['new_24h']}, за неделю {s['new_7d']})\n"
        f"Активных: за сутки {s['active_24h']}, за неделю {s['active_7d']}\n"
        f"Уведомления включены: {s['notify_on']}, заблокировано: {s['banned']}\n"
        f"Языки: {langs}\n"
        f"Ставок: {s['bets']} (открытых {s['bets_open']}), прогнозов сезона: {s['season_picks']}, лиг: {s['leagues']}\n"
        f"Предложений: {s['feedback']} (новых {s['feedback_new']})"
    )


def who(u):
    tag = f" @{html.escape(u['username'])}" if u.get("username") else ""
    return f"{html.escape(u.get('name') or '?')}{tag} (<code>{u['user_id'] if 'user_id' in u else u['id']}</code>)"


def user_card(u):
    return (
        f"<b>{html.escape(u['name'])}</b>"
        f"{' @' + html.escape(u['username']) if u.get('username') else ''}\n"
        f"ID <code>{u['id']}</code>, язык {u['lang']}, монет {u['coins']}, серия {u['streak']}\n"
        f"Уведомления: {'вкл' if u['notify'] else 'выкл'}, бан: {'да' if u['banned'] else 'нет'}\n"
        f"С нами с {str(u['created_at'])[:10]}, был(а) {str(u.get('last_seen') or '-')[:16]}"
    )


async def feedback_text(db):
    rows = await db.list_feedback("new", 10)
    if not rows:
        return "Новых предложений нет.", None
    lines = ["<b>Новые предложения</b>"]
    for r in rows:
        lines.append(f"\n#{r['id']} от {who(r)}\n{html.escape(r['text'][:600])}")
    buttons = [[InlineKeyboardButton(text=f"Прочитано #{r['id']}", callback_data=AdminCb(action="fbread", arg=str(r["id"])).pack())]
               for r in rows[:5]]
    return "\n".join(lines)[:3900], InlineKeyboardMarkup(inline_keyboard=buttons)


async def _target(db, raw):
    return await db.find_user(raw) if raw else None


@router.message(Command("admin"))
async def admin_cmd(message: Message):
    await message.answer("<b>Панель владельца</b>", reply_markup=panel_markup())


@router.message(Command("stats"))
async def stats_cmd(message: Message, db: Database):
    await message.answer(stats_text(await db.stats()))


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
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=f"Отправить {n} получателям", callback_data=AdminCb(action="bc_yes").pack()),
        InlineKeyboardButton(text="Отмена", callback_data=AdminCb(action="bc_no").pack()),
    ]])
    await message.answer("Так увидят люди. Отправляем? (получат те, у кого включены уведомления)", reply_markup=kb)


async def _run_broadcast(bot, db, admin_id, text):
    sent = failed = 0
    for u in await db.notify_users():
        if await safe_send(bot, db, u["id"], text):
            sent += 1
        else:
            failed += 1
        await asyncio.sleep(BROADCAST_PAUSE)
    await db.log_admin(admin_id, "broadcast", "all", f"sent={sent} failed={failed} text={text[:200]}")
    try:
        await bot.send_message(admin_id, f"Рассылка завершена: доставлено {sent}, не доставлено {failed}.")
    except Exception:
        log.exception("Не удалось сообщить владельцу итог рассылки")


@router.message(Command("user"))
async def user_cmd(message: Message, command: CommandObject, db: Database):
    u = await _target(db, command.args)
    await message.answer(user_card(u) if u else "Пользователь не найден. Формат: /user <i>id или @имя</i>")


@router.message(Command("grant"))
async def grant_cmd(message: Message, command: CommandObject, db: Database):
    parts = (command.args or "").split()
    try:
        amount = int(parts[1])
    except (IndexError, ValueError):
        return await message.answer("Формат: /grant <i>id или @имя сумма</i>")
    if amount == 0 or abs(amount) > MAX_GRANT:
        return await message.answer(f"Сумма от 1 до {MAX_GRANT}, минус забирает монеты.")
    u = await _target(db, parts[0])
    if not u:
        return await message.answer("Пользователь не найден.")
    coins = await db.grant_coins(u["id"], amount)
    await db.log_admin(message.from_user.id, "grant", u["id"], str(amount))
    await message.answer(f"Готово: у {html.escape(u['name'])} теперь {coins} монет.")


async def _ban(message, command, db, banned):
    u = await _target(db, command.args)
    if not u:
        return await message.answer("Пользователь не найден. Формат: /ban <i>id или @имя</i>")
    if is_admin(u["id"]):
        return await message.answer("Владельца заблокировать нельзя.")
    await db.set_banned(u["id"], banned)
    await db.log_admin(message.from_user.id, "ban" if banned else "unban", u["id"])
    await message.answer(f"{html.escape(u['name'])}: {'заблокирован' if banned else 'разблокирован'}.")


@router.message(Command("ban"))
async def ban_cmd(message: Message, command: CommandObject, db: Database):
    await _ban(message, command, db, True)


@router.message(Command("unban"))
async def unban_cmd(message: Message, command: CommandObject, db: Database):
    await _ban(message, command, db, False)


@router.callback_query(AdminCb.filter())
async def admin_callback(callback: CallbackQuery, callback_data: AdminCb, bot: Bot, db: Database):
    act, uid = callback_data.action, callback.from_user.id
    if act == "stats":
        await callback.message.answer(stats_text(await db.stats()))
    elif act == "help":
        await callback.message.answer(HELP)
    elif act == "fb":
        text, kb = await feedback_text(db)
        await callback.message.answer(text, reply_markup=kb)
    elif act == "log":
        rows = await db.recent_admin_log(10)
        lines = [f"{r['created_at'][:16]} {r['action']} {html.escape(r['target'] or '')} {html.escape((r['detail'] or '')[:60])}" for r in rows]
        await callback.message.answer("<b>Журнал</b>\n" + ("\n".join(lines) or "пусто"))
    elif act == "fbread":
        await db.set_feedback_status(callback_data.arg, "read")
        await callback.message.answer(f"Предложение #{html.escape(callback_data.arg)} отмечено прочитанным.")
    elif act == "bc_no":
        _pending.pop(uid, None)
        await callback.message.answer("Рассылка отменена.")
    elif act == "bc_yes":
        text = _pending.pop(uid, None)  # забираем сразу: двойное нажатие не запустит вторую рассылку
        if text is None:
            await callback.message.answer("Нет текста для рассылки. Начните с /broadcast.")
        else:
            task = asyncio.create_task(_run_broadcast(bot, db, uid, text))
            _tasks.add(task)
            task.add_done_callback(_tasks.discard)
            await callback.message.answer("Рассылка запущена, пришлю итог.")
    await callback.answer()
