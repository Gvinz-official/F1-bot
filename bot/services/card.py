"""Карточка-картинка с итогами квалификации.

В чатах бота кастомные эмодзи недоступны без Premium, поэтому рисуем собственные
плашки пилотов на картинке. Pillow подключается внутри функции: если его нет или
что-то пошло не так, бот просто пришлёт обычный текст (см. render_safe).
"""
import io
import logging
import re
from functools import lru_cache
from pathlib import Path

from bot.i18n import t
from bot.services import quali
from bot.services.teams import on_color, team_color

log = logging.getLogger(__name__)

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
S = 2                                # рисуем в 2 раза крупнее и уменьшаем: гладкие края
W, PAD, ROW_H, HEAD_H = 800, 36, 48, 150
BG_TOP, BG_BOTTOM = (43, 17, 72), (22, 27, 36)
MUTED, WHITE, PURPLE = (152, 163, 184), (240, 242, 246), (183, 114, 255)
GOLD, SILVER, BRONZE, RED = (255, 210, 63), (207, 214, 223), (229, 143, 82), (224, 52, 56)
EMOJI = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")


@lru_cache(maxsize=None)
def _font(name, size):
    from PIL import ImageFont
    return ImageFont.truetype(str(FONTS / name), size)


def _bold(size):
    return _font("Inter-Bold.otf", size * S)


def _medium(size):
    return _font("Inter-Medium.otf", size * S)


def _plain(text):
    """Без эмодзи и разметки: шрифт картинки их не рисует."""
    return EMOJI.sub("", re.sub(r"</?b>", "", text)).strip()


def _px(value):
    return int(round(value * S))


def _fit(draw, text, font, max_w):
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


def _wrap(draw, text, font, max_w):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def _gradient(size, top, bottom):
    from PIL import Image
    mask = Image.linear_gradient("L").resize(size)
    return Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), mask)


def render_quali_card(lang, race_name, results):
    """PNG (bytes) с протоколом квалификации."""
    from PIL import Image, ImageDraw, ImageFilter

    rows = quali.build_rows(results)
    summ = quali.summary(results)
    if summ:
        foot = quali.summary_plain(lang, summ)
    elif not quali.has_times(results):
        foot = _plain(t(lang, "quali_no_times"))
    else:
        foot = ""
    scratch = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    lines = _wrap(scratch, foot, _medium(27), _px(W - 2 * PAD - 48)) if foot else []
    card_h = (62 + 36 * len(lines)) if lines else 0
    height = HEAD_H + len(rows) * ROW_H + (24 + card_h if lines else 0) + 60

    img = _gradient((_px(W), _px(height)), BG_TOP, BG_BOTTOM).convert("RGBA")
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((_px(W * 0.55), _px(-200), _px(W * 1.3), _px(360)), fill=(224, 52, 56, 170))
    # дальше рисуем на RGB: только так Pillow честно смешивает полупрозрачные заливки
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(_px(110)))).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")

    # шапка: стартовые огни, заголовок, название гонки
    for i in range(5):
        cx, cy, r = _px(PAD + 12 + i * 30), _px(50), _px(11)
        d.ellipse((cx - r - _px(4), cy - r - _px(4), cx + r + _px(4), cy + r + _px(4)), fill=(224, 52, 56, 70))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(238, 58, 62, 255), outline=(127, 18, 22, 255), width=_px(2))
    d.text((_px(PAD), _px(104)), _plain(t(lang, "quali_img_title")), font=_bold(38), fill=WHITE, anchor="ls")
    d.text((_px(PAD), _px(134)), quali.race_title(lang, race_name), font=_medium(24), fill=MUTED, anchor="ls")

    # строки протокола
    for i, r in enumerate(rows):
        y0 = HEAD_H + i * ROW_H
        cy = y0 + ROW_H / 2
        if i == 0:
            d.rounded_rectangle((_px(PAD - 14), _px(y0 + 3), _px(W - PAD + 14), _px(y0 + ROW_H - 3)),
                                radius=_px(10), fill=(255, 210, 63, 34))
        elif i % 2 == 0:
            d.rounded_rectangle((_px(PAD - 14), _px(y0 + 3), _px(W - PAD + 14), _px(y0 + ROW_H - 3)),
                                radius=_px(10), fill=(255, 255, 255, 14))
        pos_color = {1: GOLD, 2: SILVER, 3: BRONZE}.get(r["pos"], MUTED)
        d.text((_px(PAD + 30), _px(cy)), str(r["pos"]), font=_bold(26), fill=pos_color, anchor="rm")

        x0, color = PAD + 46, team_color(r["team_id"])
        d.rounded_rectangle((_px(x0), _px(cy - 16), _px(x0 + 74), _px(cy + 16)), radius=_px(8), fill=color + (255,))
        d.text((_px(x0 + 37), _px(cy)), r["code"], font=_bold(20), fill=on_color(color), anchor="mm")

        nx = x0 + 74 + 16
        name = _fit(d, r["family"], _bold(27), _px(W - PAD - 190 - nx))
        d.text((_px(nx), _px(cy)), name, font=_bold(27), fill=WHITE, anchor="lm")
        if r["text"]:
            fill = PURPLE if i == 0 else (WHITE if r["kind"] == "time" else (205, 212, 226))
            d.text((_px(W - PAD), _px(cy)), r["text"], font=_bold(27) if i == 0 else _medium(27), fill=fill, anchor="rm")
        if i + 1 < len(rows) and r["seg"] != rows[i + 1]["seg"]:  # линия отсева между Q3, Q2 и Q1
            for x in range(PAD, W - PAD, 14):
                d.line((_px(x), _px(y0 + ROW_H), _px(x + 7), _px(y0 + ROW_H)), fill=RED + (200,), width=_px(2))

    # «Главное»
    if lines:
        top = HEAD_H + len(rows) * ROW_H + 24
        d.rounded_rectangle((_px(PAD - 14), _px(top), _px(W - PAD + 14), _px(top + card_h)), radius=_px(14), fill=(255, 255, 255, 18))
        d.rounded_rectangle((_px(PAD - 14), _px(top + 12), _px(PAD - 9), _px(top + card_h - 12)), radius=_px(3), fill=PURPLE + (255,))
        d.text((_px(PAD + 10), _px(top + 34)), _plain(t(lang, "quali_main")), font=_bold(22), fill=MUTED, anchor="ls")
        for j, line in enumerate(lines):
            d.text((_px(PAD + 10), _px(top + 70 + j * 36)), line, font=_medium(27), fill=WHITE, anchor="ls")

    d.text((_px(W - PAD), _px(height - 22)), "F1 Tracker", font=_bold(20), fill=(120, 130, 150), anchor="rs")

    out = io.BytesIO()
    img.resize((W, height), Image.LANCZOS).save(out, "PNG", optimize=True)
    return out.getvalue()


def render_safe(lang, race_name, results):
    """PNG или None: любая ошибка рисования не должна мешать отправке итогов."""
    try:
        return render_quali_card(lang, race_name, results)
    except Exception:
        log.exception("Не удалось нарисовать карточку квалификации")
        return None
