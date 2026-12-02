"""Флаги по национальности пилота и имена пилотов (на русском, если язык русский)."""
import unicodedata

FLAGS = {
    "italian": "🇮🇹", "british": "🇬🇧", "australian": "🇦🇺", "french": "🇫🇷", "dutch": "🇳🇱", "monegasque": "🇲🇨",
    "spanish": "🇪🇸", "german": "🇩🇪", "finnish": "🇫🇮", "mexican": "🇲🇽", "canadian": "🇨🇦", "japanese": "🇯🇵",
    "thai": "🇹🇭", "chinese": "🇨🇳", "danish": "🇩🇰", "argentine": "🇦🇷", "argentinian": "🇦🇷", "brazilian": "🇧🇷",
    "swedish": "🇸🇪", "american": "🇺🇸", "new zealander": "🇳🇿", "estonian": "🇪🇪", "belgian": "🇧🇪", "swiss": "🇨🇭",
    "polish": "🇵🇱", "austrian": "🇦🇹", "russian": "🇷🇺", "venezuelan": "🇻🇪", "indonesian": "🇮🇩", "hungarian": "🇭🇺",
    "portuguese": "🇵🇹", "colombian": "🇨🇴", "irish": "🇮🇪", "czech": "🇨🇿", "malaysian": "🇲🇾", "indian": "🇮🇳",
    "chilean": "🇨🇱", "south african": "🇿🇦", "uruguayan": "🇺🇾", "liechtensteiner": "🇱🇮", "bulgarian": "🇧🇬",
    "norwegian": "🇳🇴", "israeli": "🇮🇱", "korean": "🇰🇷", "turkish": "🇹🇷", "emirati": "🇦🇪", "saudi": "🇸🇦",
}

RU_GIVEN = {
    "kimi": "Кими", "andrea kimi": "Кими", "george": "Джордж", "lando": "Ландо", "oscar": "Оскар", "isack": "Исак",
    "max": "Макс", "charles": "Шарль", "arvid": "Арвид", "lewis": "Льюис", "liam": "Лиам", "oliver": "Оливер",
    "pierre": "Пьер", "gabriel": "Габриэл", "franco": "Франко", "rafael": "Рафаэль", "nico": "Нико", "carlos": "Карлос",
    "alexander": "Александр", "alex": "Алекс", "fernando": "Фернандо", "lance": "Лэнс", "valtteri": "Валттери",
    "sergio": "Серхио", "esteban": "Эстебан", "yuki": "Юки", "jack": "Джек", "kevin": "Кевин", "daniel": "Даниэль",
    "guanyu": "Гуаньюй", "logan": "Логан", "nyck": "Ник",
}
RU_FAMILY = {
    "antonelli": "Антонелли", "russell": "Расселл", "norris": "Норрис", "piastri": "Пиастри", "hadjar": "Хаджар",
    "verstappen": "Ферстаппен", "leclerc": "Леклер", "lindblad": "Линдблад", "hamilton": "Хэмилтон",
    "lawson": "Лоусон", "bearman": "Бирман", "gasly": "Гасли", "bortoleto": "Бортолето", "colapinto": "Колапинто",
    "camara": "Камара", "hulkenberg": "Хюлькенберг", "sainz": "Сайнс", "albon": "Албон", "alonso": "Алонсо",
    "stroll": "Стролл", "bottas": "Боттас", "perez": "Перес", "ocon": "Окон", "tsunoda": "Цунода", "doohan": "Дуэн",
    "magnussen": "Магнуссен", "ricciardo": "Риккардо", "zhou": "Чжоу", "sargeant": "Сарджент", "de vries": "де Фрис",
}


def _norm(text):
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return text.strip().lower()


def flag(nationality):
    return FLAGS.get(_norm(nationality), "🏁")


def _initial(given):
    parts = str(given or "").split()
    return (parts[-1][:1].upper() + ".") if parts else ""


def short_name(lang, given, family):
    """«К. Антонелли» (рус.) или «K. Antonelli»."""
    if lang == "ru":
        ru_given, ru_family = RU_GIVEN.get(_norm(given)), RU_FAMILY.get(_norm(family))
        if ru_family:
            initial = ("Дж." if ru_given.startswith("Дж") else ru_given[:1] + ".") if ru_given else _initial(given)
            return f"{initial} {ru_family}"
    return f"{_initial(given)} {family}".strip()


def full_name(lang, given, family):
    """«Кими Антонелли» (рус.) или «Kimi Antonelli»."""
    if lang == "ru":
        ru_given, ru_family = RU_GIVEN.get(_norm(given)), RU_FAMILY.get(_norm(family))
        if ru_given and ru_family:
            return f"{ru_given} {ru_family}"
    return f"{given} {family}".strip()
