"""Итоги сезона для одного человека: чистая функция поверх статистики из базы."""
from collections import Counter


def build(stats, quiz, replay, season):
    """stats: db.wrapped_stats; quiz: db.quiz_totals; replay: db.replay_totals."""
    u, bets = stats["user"], stats["bets"]
    settled = [b for b in bets if b["status"] in ("won", "lost")]
    won = sum(1 for b in settled if b["status"] == "won")
    staked = sum(b["stake"] for b in settled)
    paid = sum(b["payout"] or 0 for b in settled if b["status"] == "won")
    kinds = Counter(b["kind"] for b in bets)
    fav_kind = kinds.most_common(1)[0][0] if kinds else None
    best = max((b["payout"] or 0 for b in settled if b["status"] == "won"), default=0)
    return {
        "season": str(season),
        "name": u["name"],
        "bets": {"count": len(bets), "settled": len(settled), "won": won, "lost": len(settled) - won,
                 "win_rate": round(100 * won / len(settled)) if settled else None,
                 "net": paid - staked, "best_payout": best, "fav_kind": fav_kind},
        "picks": [{"kind": p["kind"], "pick": p["pick"], "status": p["status"], "reward": p["reward"]} for p in stats["pick"]],
        "coins": u["coins"], "rank": stats["coins_rank"], "players": stats["players"],
        "streak": u["streak"], "best_reaction": u["best_reaction"], "achievements": stats["achievements"],
        "quiz": quiz, "replay": replay, "fav_driver": u.get("fav_driver"),
        "empty": not bets and not quiz["answered"] and not replay["plays"],
    }
