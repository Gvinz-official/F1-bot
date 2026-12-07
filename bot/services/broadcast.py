"""Рассылка владельца всем, у кого включены уведомления. Общая для команды бота и вкладки в приложении."""
import asyncio
import logging

log = logging.getLogger(__name__)
PAUSE = 0.06      # ~16 сообщений в секунду: с запасом под лимит Telegram (30)
_tasks = set()    # ссылки на фоновые рассылки, чтобы их не убрал сборщик мусора


async def run(send, db, admin_id, text, report=None, pause=PAUSE):
    """send(user_id, text) -> bool. report(text) сообщает владельцу итог."""
    sent = failed = 0
    for u in await db.notify_users():
        if await send(u["id"], text):
            sent += 1
        else:
            failed += 1
        await asyncio.sleep(pause)
    await db.log_admin(admin_id, "broadcast", "all", f"sent={sent} failed={failed} text={text[:200]}")
    if report:
        try:
            await report(f"Рассылка завершена: доставлено {sent}, не доставлено {failed}.")
        except Exception:
            log.exception("Не удалось сообщить владельцу итог рассылки")
    return sent, failed


def start(send, db, admin_id, text, report=None, pause=PAUSE):
    """Запускает рассылку в фоне и сразу возвращает управление."""
    task = asyncio.create_task(run(send, db, admin_id, text, report, pause))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


async def wait_all():
    if _tasks:
        await asyncio.gather(*_tasks)
