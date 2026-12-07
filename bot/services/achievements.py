"""Достижения: чистые функции поверх статистики пользователя (см. db.achievement_stats).

Условия зависят только от накопленных данных, поэтому награда не теряется,
даже если человек не открывал профиль в нужный момент (кроме текущей серии дней).
Монет за достижения нет: это значки, а не способ нафармить экономику.
"""

# (ключ, показатель статистики, порог, "ge" — не меньше, "le" — не больше)
ACHIEVEMENTS = (
    ("first_bet", "bets", 1, "ge"),
    ("first_win", "wins", 1, "ge"),
    ("wins_3", "wins", 3, "ge"),
    ("wins_10", "wins", 10, "ge"),
    ("streak_3", "streak", 3, "ge"),
    ("streak_7", "streak", 7, "ge"),
    ("react_300", "best_reaction", 300, "le"),
    ("react_250", "best_reaction", 250, "le"),
    ("react_200", "best_reaction", 200, "le"),
    ("friend_1", "friends", 1, "ge"),
    ("friends_5", "friends", 5, "ge"),
    ("league_join", "leagues", 1, "ge"),
    ("coins_5000", "coins", 5000, "ge"),
    ("quiz_10", "quiz_correct", 10, "ge"),
    ("quiz_perfect", "quiz_perfect", 1, "ge"),
    ("replay_perfect", "replay_perfect", 1, "ge"),
)
KEYS = tuple(a[0] for a in ACHIEVEMENTS)


def _reached(value, target, op):
    if value is None:
        return False
    return value >= target if op == "ge" else value <= target


def evaluate(stats):
    """Ключи достижений, условия которых выполнены сейчас."""
    return [key for key, stat, target, op in ACHIEVEMENTS if _reached(stats.get(stat), target, op)]


def describe(stats, earned):
    """Список для API: что получено и как далеко до цели."""
    out = []
    for key, stat, target, op in ACHIEVEMENTS:
        cur = stats.get(stat)
        out.append({
            "key": key, "earned": key in earned, "cur": cur, "target": target, "op": op,
        })
    return out


async def refresh(db, user_id):
    """Выдаёт новые достижения. -> (список для API, ключи, полученные только что)"""
    stats = await db.achievement_stats(user_id)
    if stats is None:
        return [], []
    fresh = await db.grant_achievements(user_id, evaluate(stats))
    earned = await db.earned_achievements(user_id)
    return describe(stats, earned), fresh
