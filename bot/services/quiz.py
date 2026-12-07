"""Ежедневная викторина: 3 вопроса в день, у всех один и тот же набор.

Два вопроса берутся из статического банка (quizbank), третий строится из архива Jolpica
(«кто выиграл гонку N года»). Если архив недоступен, третий тоже берётся из банка.
Набор дня один раз пишется в базу, поэтому все пользователи видят одно и то же,
а ответы не лежат на клиенте: они приходят только после ответа.
"""
import json
import logging
import random
from datetime import date

from bot.services import quali
from bot.services.quizbank import LANGS, POOL

log = logging.getLogger(__name__)
PER_DAY = 3
REWARD = 20           # монет за верный ответ: до 60 в день
SEED = 26             # фиксированная перестановка банка: порядок вопросов не меняется между перезапусками


def _shuffled_pool():
    pool = list(POOL)
    random.Random(SEED).shuffle(pool)
    return pool


def _static_for(day, count):
    """Подряд идущие вопросы банка: без повторов, пока банк не пройден целиком."""
    pool = _shuffled_pool()
    n = date.fromisoformat(day).toordinal() * 2
    return [pool[(n + i) % len(pool)] for i in range(count)]


def finalize(question, rng):
    """Перемешивает варианты и запоминает номер верного. Верный в банке всегда первый."""
    order = list(range(len(question["opts"])))
    rng.shuffle(order)
    return {
        "id": question["id"],
        "q": question["q"],
        "opts": {lang: [question["opts"][i][lang] for i in order] for lang in LANGS},
        "correct": order.index(0),
    }


async def archive_question(f1, day):
    """Вопрос «кто выиграл гонку» из случайной гонки 2005-2024 (выбор зависит только от даты)."""
    rng = random.Random(f"archive{day}")
    for _ in range(4):  # у отдельных гонок архив может не ответить, пробуем ещё
        season = rng.randint(2005, 2024)
        try:
            races = await f1.get_season_rounds(str(season))
            if not races:
                continue
            race = rng.choice(races)
            data = await f1.get_results_any(str(season), race["round"])
            results = (data or {}).get("Results") or []
            if len(results) < 6 or results[0].get("position") != "1":
                continue
            name = lambda r: f'{r["Driver"]["givenName"]} {r["Driver"]["familyName"]}'  # noqa: E731
            winner = name(results[0])
            others = [name(r) for r in results[1:10] if name(r) != winner]
            if len(set(others)) < 3:
                continue
            wrong = rng.sample(sorted(set(others)), 3)
            title = {lang: quali.race_title(lang, race["raceName"]) for lang in LANGS}
            return {"id": f"a-{season}-{race['round']}", "q": {
                "en": f"Who won the {race['raceName']} in {season}?",
                "ru": f"Кто выиграл гонку «{title['ru']}» в {season} году?",
                "uz": f"{season}-yilda {title['uz']} poygasida kim g'olib bo'lgan?",
            }, "opts": [{lang: x for lang in LANGS} for x in [winner] + wrong]}
        except Exception as e:  # архив необязателен
            log.info("Вопрос из архива не собран: %s", e)
    return None


async def build_day(day, f1=None):
    qs = _static_for(day, PER_DAY - 1)
    extra = await archive_question(f1, day) if f1 is not None else None
    qs.append(extra or _static_for(day, PER_DAY)[-1])
    rng = random.Random(f"opts{day}")
    return {"day": day, "qs": [finalize(q, rng) for q in qs]}


async def get_day(db, f1, day):
    """Набор дня: из базы или собранный и записанный (при гонке записей побеждает первый)."""
    raw = await db.quiz_day(day)
    if raw is None:
        raw = await db.save_quiz_day(day, json.dumps(await build_day(day, f1), ensure_ascii=False))
    return json.loads(raw)


def public_view(data, lang, answers):
    """Для клиента: вопросы и варианты на нужном языке; верный ответ только для уже отвеченных."""
    out = []
    for i, q in enumerate(data["qs"]):
        item = {"idx": i, "q": q["q"].get(lang) or q["q"]["en"], "options": q["opts"].get(lang) or q["opts"]["en"]}
        if i in answers:
            a = answers[i]
            item["answer"] = {"choice": a["choice"], "correct": bool(a["correct"]), "right": q["correct"], "reward": a["reward"]}
        out.append(item)
    return out
