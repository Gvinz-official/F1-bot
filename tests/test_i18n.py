"""Запуск: python -m tests.test_i18n  (для проверки приложения нужен node)."""
import asyncio
import json
import re
import subprocess

from bot.db import Database
from bot.i18n import TEXTS, t
from bot.services import card, ics, quali
from tests.test_backend import QUALI, FakeF1

PLACEHOLDER = re.compile(r"\{(\w+)\}")


def check_table(name, base, other, lang):
    assert set(base) == set(other), (name, lang, "нет:", sorted(set(base) - set(other)), "лишние:", sorted(set(other) - set(base)))
    for key, text in base.items():
        assert set(PLACEHOLDER.findall(text)) == set(PLACEHOLDER.findall(other[key])), (name, lang, key, text, other[key])
        for tag in ("b", "i", "code"):  # парные теги HTML, иначе Telegram отклонит сообщение
            assert other[key].count(f"<{tag}>") == other[key].count(f"</{tag}>"), (name, lang, key)
        if name == "bot":
            other[key].format(**{p: "x" for p in PLACEHOLDER.findall(other[key])})  # нет лишних фигурных скобок
    # переводы не должны быть пустыми там, где пуст не оригинал
    for key in base:
        assert bool(base[key]) == bool(other[key]), (name, lang, key)


def test_bot_texts():
    for lang in ("ru", "uz"):
        check_table("bot", TEXTS["en"], TEXTS[lang], lang)
    assert "Kvalifikatsiya" in t("uz", "btn_quali") and t("zz", "btn_quali") == t("en", "btn_quali")


def test_webapp_texts():
    code = ("const fs=require('fs');let src='';for (const f of ['i18n.js','i18n_uz.js']) src+=fs.readFileSync('webapp/js/'+f,'utf8')+'\\n';"
            "const I=new Function(src+';return I18N;')();console.log(JSON.stringify(I));")
    data = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
    assert set(data) == {"en", "ru", "uz"}, set(data)
    for lang in ("ru", "uz"):
        check_table("webapp", data["en"], data[lang], lang)


def test_uzbek_pieces():
    assert quali.race_title("uz", "Qatar Grand Prix") == "Qatar Gran-prisi" and quali.race_title("uz", "Unknown GP") == "Unknown GP"
    text = quali.build_text("uz", "Qatar Grand Prix", QUALI)
    assert "Natijalar: Kvalifikatsiya" in text and "atigi 0.128 soniya ortda" in text and "Yakuniy protokol" in text
    f1 = FakeF1()
    unfolded = ics.build_ics([f1.past, f1.future], "uz").replace("\r\n ", "")
    assert "Kvalifikatsiya" in unfolded and "2-bosqich" in unfolded and "daqiqadan keyin" in unfolded
    png = card.render_quali_card("uz", "Qatar Grand Prix", QUALI)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


async def test_default_language():
    db = Database(":memory:")
    langs = {}
    for uid, code in ((1, "uz"), (2, "uz-UZ"), (3, "ru"), (4, "kk"), (5, "en"), (6, None), (7, "de")):
        langs[code] = (await db.upsert_user(uid, f"U{uid}", None, code))["lang"]
    assert langs == {"uz": "uz", "uz-UZ": "uz", "ru": "ru", "kk": "ru", "en": "en", None: "en", "de": "en"}, langs


def main():
    test_bot_texts(); print("bot texts ok")
    test_webapp_texts(); print("webapp texts ok")
    test_uzbek_pieces(); print("uzbek pieces ok")
    asyncio.run(test_default_language()); print("default language ok")
    print("ALL OK")


if __name__ == "__main__":
    main()
