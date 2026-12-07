"""Карточки для пересылки друзьям: прогноз на гонку, результат теста реакции, профиль.

Рисуются так же, как карточка квалификации (Pillow, шрифты Inter, без эмодзи).
Бот присылает картинку в личный чат, оттуда её можно переслать куда угодно.
Тексты карточек лежат здесь же, чтобы не раздувать таблицы бота.
"""
import io
import logging

from bot.services import card, quali

log = logging.getLogger(__name__)

W, H, PAD = 800, 1080, 56

L = {
    "en": {
        "bet": "My prediction", "reaction": "My reaction time", "profile": "My F1 Tracker profile",
        "winner": "Race winner", "podium": "Podium finish", "pole": "Pole position", "h2h": "Teammate duel",
        "vs": "vs", "odds": "Odds", "stake": "Stake", "coins": "Coins", "streak": "Day streak",
        "best": "Personal best", "friends": "Friends", "badges": "Badges", "ms": "ms",
        "cta": "Join me in F1 Tracker", "virtual": "Virtual coins. Just for fun.",
        "caption_bet": "My F1 prediction for the {race}. Think you can do better?",
        "caption_reaction": "My reaction time at the lights: {ms} ms. Can you beat it?",
        "caption_profile": "My F1 Tracker profile. Join me!",
        "join": "Join:",
        "wrapped": "My F1 season", "bets_won": "bets won", "win_rate": "Win rate", "net": "Net coins",
        "quiz": "Quiz answers", "rank": "Rank", "replay": "Replay points",
        "caption_wrapped": "My F1 Tracker season {season}. Can you beat it?",
    },
    "ru": {
        "bet": "Мой прогноз", "reaction": "Моя реакция", "profile": "Мой профиль F1 Tracker",
        "winner": "Победитель гонки", "podium": "Попадёт на подиум", "pole": "Поул-позиция", "h2h": "Дуэль напарников",
        "vs": "против", "odds": "Коэффициент", "stake": "Ставка", "coins": "Монеты", "streak": "Дней подряд",
        "best": "Лучший результат", "friends": "Друзья", "badges": "Достижения", "ms": "мс",
        "cta": "Играй со мной в F1 Tracker", "virtual": "Виртуальные монеты. Только для развлечения.",
        "caption_bet": "Мой прогноз на {race}. Сможешь лучше?",
        "caption_reaction": "Моя реакция на старте: {ms} мс. Сможешь быстрее?",
        "caption_profile": "Мой профиль в F1 Tracker. Присоединяйся!",
        "join": "Присоединяйся:",
        "wrapped": "Мой сезон Ф1", "bets_won": "ставок выиграно", "win_rate": "Точность", "net": "Итог в монетах",
        "quiz": "Верных ответов", "rank": "Место", "replay": "Очки повторов",
        "caption_wrapped": "Мой сезон {season} в F1 Tracker. Сможешь лучше?",
    },
    "uz": {
        "bet": "Mening bashoratim", "reaction": "Mening reaksiyam", "profile": "F1 Tracker profilim",
        "winner": "Poyga g'olibi", "podium": "Podiumga chiqadi", "pole": "Pol-pozitsiya", "h2h": "Jamoadoshlar dueli",
        "vs": "qarshi", "odds": "Koeffitsiyent", "stake": "Stavka", "coins": "Tangalar", "streak": "Ketma-ket kunlar",
        "best": "Eng yaxshi natija", "friends": "Do'stlar", "badges": "Yutuqlar", "ms": "ms",
        "cta": "Men bilan F1 Tracker'da o'ynang", "virtual": "Virtual tangalar. Faqat o'yin-kulgi uchun.",
        "caption_bet": "{race} uchun bashoratim. Yaxshiroq qila olasizmi?",
        "caption_reaction": "Startdagi reaksiyam: {ms} ms. Tezroq bo'la olasizmi?",
        "caption_profile": "F1 Tracker'dagi profilim. Qo'shiling!",
        "join": "Qo'shiling:",
        "wrapped": "Mening F1 mavsumim", "bets_won": "garov yutildi", "win_rate": "Aniqlik", "net": "Tangalardagi natija",
        "quiz": "To'g'ri javoblar", "rank": "O'rin", "replay": "Takror ochkolari",
        "caption_wrapped": "F1 Tracker'dagi {season} mavsumim. Yaxshiroq qila olasizmi?",
    },
}


def texts(lang):
    return L.get(lang) or L["en"]


def caption(lang, kind, data, link=""):
    """Подпись под картинкой (HTML: имя и гонка экранируются при сборке в сервере)."""
    s = texts(lang)
    race = quali.race_title(lang, data.get("race", "")) if data.get("race") else ""
    text = s["caption_" + kind].format(race=race, ms=data.get("ms", ""), season=data.get("season", ""))
    return f"{text}\n\n{s['join']} {link}".strip() if link else text


def _chip(d, x, y, w, label, value, bold, medium, muted, white, accent=None):
    d.rounded_rectangle((card._px(x), card._px(y), card._px(x + w), card._px(y + 118)), radius=card._px(16),
                        fill=(255, 255, 255, 20))
    d.text((card._px(x + 22), card._px(y + 38)), label, font=medium(22), fill=muted, anchor="ls")
    d.text((card._px(x + 22), card._px(y + 90)), value, font=bold(40), fill=accent or white, anchor="ls")


def render_share_card(lang, kind, data):
    """PNG (bytes). kind: 'bet' | 'reaction' | 'profile' | 'wrapped'."""
    from PIL import Image, ImageDraw, ImageFilter

    s = texts(lang)
    px, bold, medium = card._px, card._bold, card._medium
    img = card._gradient((px(W), px(H)), card.BG_TOP, card.BG_BOTTOM).convert("RGBA")
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((px(W * 0.35), px(-260), px(W * 1.4), px(420)), fill=(224, 52, 56, 170))
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(px(120)))).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    muted, white = card.MUTED, card.WHITE

    for i in range(5):  # стартовые огни
        cx, cy, r = px(PAD + 12 + i * 32), px(70), px(12)
        d.ellipse((cx - r - px(4), cy - r - px(4), cx + r + px(4), cy + r + px(4)), fill=(224, 52, 56, 70))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(238, 58, 62, 255), outline=(127, 18, 22, 255), width=px(2))
    d.text((px(W - PAD), px(78)), "F1 Tracker", font=bold(26), fill=(170, 180, 200), anchor="rs")
    d.text((px(PAD), px(190)), card._plain(s[kind]), font=medium(34), fill=muted, anchor="ls")
    name = card._fit(d, card._plain(data.get("name", "")), medium(30), px(W - 2 * PAD))
    d.text((px(PAD), px(234)), name, font=medium(30), fill=white, anchor="ls")

    inner = W - 2 * PAD
    gap = 20
    half = (inner - gap) // 2

    if kind == "reaction":
        d.text((px(PAD), px(520)), str(data["ms"]), font=bold(210), fill=white, anchor="ls")
        w = d.textlength(str(data["ms"]), font=bold(210)) / card.S
        d.text((px(PAD + w + 14), px(520)), s["ms"], font=bold(56), fill=card.PURPLE, anchor="ls")
        if data.get("best"):
            _chip(d, PAD, 620, half, s["best"], f"{data['best']} {s['ms']}", bold, medium, muted, white, card.PURPLE)
        if data.get("streak"):
            _chip(d, PAD + half + gap, 620, half, s["streak"], str(data["streak"]), bold, medium, muted, white)
    elif kind == "bet":
        race = quali.race_title(lang, data.get("race", ""))
        d.text((px(PAD), px(330)), card._fit(d, race, medium(30), px(inner)), font=medium(30), fill=muted, anchor="ls")
        label = s.get(data["kind"], data["kind"])
        d.rounded_rectangle((px(PAD), px(360), px(PAD + d.textlength(label, font=medium(26)) / card.S + 40), px(414)),
                            radius=px(27), fill=(183, 114, 255, 60))
        d.text((px(PAD + 20), px(396)), label, font=medium(26), fill=(222, 196, 255), anchor="ls")
        pick = card._plain(data["pick_name"])
        lines = card._wrap(d, pick, bold(76), px(inner))[:3]
        for i, line in enumerate(lines):
            d.text((px(PAD), px(520 + i * 92)), line, font=bold(76), fill=white, anchor="ls")
        y = 520 + len(lines) * 92 - 30
        if data.get("opponent_name"):
            d.text((px(PAD), px(y + 36)), f"{s['vs']} {card._plain(data['opponent_name'])}",
                   font=medium(34), fill=muted, anchor="ls")
        _chip(d, PAD, 700, half, s["odds"], f"{data['odds']:.2f}", bold, medium, muted, white, card.GOLD)
        _chip(d, PAD + half + gap, 700, half, s["stake"], str(data["stake"]), bold, medium, muted, white)
    elif kind == "wrapped":
        d.text((px(PAD), px(470)), f"{data['bets_won']}/{data['bets_settled']}", font=bold(170), fill=white, anchor="ls")
        d.text((px(PAD), px(530)), f"{s['bets_won']} · {data['season']}", font=medium(32), fill=muted, anchor="ls")
        rate = f"{data['win_rate']}%" if data.get("win_rate") is not None else "-"
        net = f"{data['net']:+,}".replace(",", " ")
        _chip(d, PAD, 590, half, s["win_rate"], rate, bold, medium, muted, white, card.PURPLE)
        _chip(d, PAD + half + gap, 590, half, s["net"], net, bold, medium, muted, white, card.GOLD)
        _chip(d, PAD, 590 + 118 + gap, half, s["quiz"], str(data["quiz_correct"]), bold, medium, muted, white)
        _chip(d, PAD + half + gap, 590 + 118 + gap, half, s["rank"], f"#{data['rank']}", bold, medium, muted, white)
    else:  # profile
        d.text((px(PAD), px(470)), f"{data['coins']:,}".replace(",", " "), font=bold(120), fill=card.GOLD, anchor="ls")
        d.text((px(PAD), px(520)), s["coins"], font=medium(32), fill=muted, anchor="ls")
        _chip(d, PAD, 580, half, s["streak"], str(data["streak"]), bold, medium, muted, white)
        best = f"{data['best']} {s['ms']}" if data.get("best") else "-"
        _chip(d, PAD + half + gap, 580, half, s["best"], best, bold, medium, muted, white, card.PURPLE)
        _chip(d, PAD, 580 + 118 + gap, half, s["friends"], str(data["friends"]), bold, medium, muted, white)
        _chip(d, PAD + half + gap, 580 + 118 + gap, half, s["badges"], f"{data['ach']}/{data['ach_total']}",
              bold, medium, muted, white)

    d.rounded_rectangle((px(PAD), px(H - 190), px(W - PAD), px(H - 100)), radius=px(20), fill=(224, 52, 56, 255))
    d.text((px(W / 2), px(H - 145)), s["cta"], font=bold(32), fill=(255, 255, 255), anchor="mm")
    d.text((px(W / 2), px(H - 56)), s["virtual"], font=medium(22), fill=(120, 130, 150), anchor="ms")

    out = io.BytesIO()
    img.resize((W, H), Image.LANCZOS).save(out, "PNG", optimize=True)
    return out.getvalue()


def render_safe(lang, kind, data):
    try:
        return render_share_card(lang, kind, data)
    except Exception:
        log.exception("Не удалось нарисовать карточку «%s»", kind)
        return None
