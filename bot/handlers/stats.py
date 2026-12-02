import asyncio
import html
import logging

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BufferedInputFile, Message

from bot.i18n import DIVIDER, t
from bot.keyboards.menu import quali_card_menu
from bot.services import card, quali, sessionmsg
from bot.services.f1_client import F1Client

log = logging.getLogger(__name__)
router = Router()


async def build_standings_text(f1: F1Client, lang):
    standings = await f1.get_standings()
    if not standings:
        return t(lang, "waiting_season")
    lines = [t(lang, "drivers_title"), DIVIDER]
    for row in standings:
        driver = html.escape(row["Driver"]["familyName"])
        team = html.escape(row["Constructors"][-1]["name"])
        lines.append(f"<b>{row['position']}. {driver} </b><i>( {team} )</i><b> - </b> {row['points']}")
    return "\n".join(lines)


async def build_constructors_text(f1: F1Client, lang):
    standings = await f1.get_constructor_standings()
    if not standings:
        return t(lang, "waiting_season")
    lines = [t(lang, "constructors_title"), DIVIDER]
    wins_word = t(lang, "wins")
    for row in standings:
        team = html.escape(row["Constructor"]["name"])
        lines.append(
            f"<b>{row['position']}. {team} </b><i>( {row['wins']} {wins_word} )</i><b> - </b> {row['points']}"
        )
    return "\n".join(lines)


async def build_results_text(f1: F1Client, lang):
    race = await f1.get_last_results()
    if race is None:
        return t(lang, "results_empty")
    return sessionmsg.format_message(lang, "race", race["raceName"], sessionmsg.rows_from_race(race["Results"]))


async def build_driver_text(f1: F1Client, query: str, lang):
    standings = await f1.get_standings()
    query = query.strip().lower()
    matches = [
        row for row in standings
        if query in row["Driver"]["familyName"].lower()
        or query in row["Driver"]["givenName"].lower()
        or query == (row["Driver"].get("code") or "").lower()
    ]
    if not matches:
        return t(lang, "driver_not_found", query=html.escape(query))
    if len(matches) > 1:
        names = [html.escape(row["Driver"]["familyName"]) for row in matches]
        return f"{t(lang, 'driver_many')} {', '.join(names)}"
    row = matches[0]
    d = row["Driver"]
    return t(
        lang, "driver_card",
        name=html.escape(f"{d['givenName']} {d['familyName']}"),
        code=d.get("code", "—"),
        nat=html.escape(d.get("nationality", "—")),
        team=html.escape(row["Constructors"][-1]["name"]),
        pos=row["position"], wins=row["wins"], points=row["points"],
    )


@router.message(Command("driver"))
async def driver_command(message: Message, command: CommandObject, f1: F1Client, lang: str):
    query = command.args
    if not query:
        await message.answer(t(lang, "driver_usage"))
        return
    if len(query) > 30:
        await message.answer(t(lang, "driver_too_long"))
        return
    await message.answer(await build_driver_text(f1, query, lang))


async def send_quali(message: Message, f1: F1Client, lang):
    """Итоги квалификации текстом (флаги, цвета команд, времена); картинка по кнопке."""
    race = await f1.get_latest_qualifying()
    if race is None:
        await message.answer(t(lang, "quali_empty"))
        return
    rows = sessionmsg.rows_from_quali(race["QualifyingResults"])
    await message.answer(sessionmsg.format_message(lang, "quali", race["raceName"], rows), reply_markup=quali_card_menu(lang))


async def send_quali_card(message: Message, f1: F1Client, lang):
    """Та же квалификация картинкой-карточкой."""
    race = await f1.get_latest_qualifying()
    if race is None:
        await message.answer(t(lang, "quali_empty"))
        return
    name, results = race["raceName"], race["QualifyingResults"]
    png = await asyncio.to_thread(card.render_safe, lang, name, results)
    if not png:
        await message.answer(quali.build_text(lang, name, results))
        return
    try:
        await message.answer_photo(BufferedInputFile(png, "quali.png"), caption=quali.caption(lang, name, results))
    except TelegramAPIError as e:
        log.warning("Картинку не приняли (%s), шлём текстом", e)
        await message.answer(quali.build_text(lang, name, results))


@router.message(Command("quali", "qualifying"))
async def quali_command(message: Message, f1: F1Client, lang: str):
    await send_quali(message, f1, lang)


@router.message(Command("results"))
async def results_command(message: Message, f1: F1Client, lang: str):
    await message.answer(await build_results_text(f1, lang))


@router.message(Command("standings"))
async def standings_command(message: Message, f1: F1Client, lang: str):
    await message.answer(await build_standings_text(f1, lang))


@router.message(Command("constructors"))
async def constructors_command(message: Message, f1: F1Client, lang: str):
    await message.answer(await build_constructors_text(f1, lang))


if __name__ == "__main__":

    async def check():
        f1 = F1Client()
        print(await build_standings_text(f1, "ru"))
        await f1.close()

    asyncio.run(check())
