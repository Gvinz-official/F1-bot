"""Банк вопросов ежедневной викторины. Только проверенные факты, без внешних источников.

Вопрос: {"id", "q": {en, ru, uz}, "opts": [{en, ru, uz}, ...]}, где верный ответ всегда первый;
перемешивает варианты quiz.build_day. Имена людей и трасс одинаковы во всех языках, переводятся
страны, цвета и короткие фразы.
"""
import random

LANGS = ("en", "ru", "uz")

CHAMPIONS = {
    1970: "Jochen Rindt", 1971: "Jackie Stewart", 1972: "Emerson Fittipaldi", 1973: "Jackie Stewart",
    1974: "Emerson Fittipaldi", 1975: "Niki Lauda", 1976: "James Hunt", 1977: "Niki Lauda", 1978: "Mario Andretti",
    1979: "Jody Scheckter", 1980: "Alan Jones", 1981: "Nelson Piquet", 1982: "Keke Rosberg", 1983: "Nelson Piquet",
    1984: "Niki Lauda", 1985: "Alain Prost", 1986: "Alain Prost", 1987: "Nelson Piquet", 1988: "Ayrton Senna",
    1989: "Alain Prost", 1990: "Ayrton Senna", 1991: "Ayrton Senna", 1992: "Nigel Mansell", 1993: "Alain Prost",
    1994: "Michael Schumacher", 1995: "Michael Schumacher", 1996: "Damon Hill", 1997: "Jacques Villeneuve",
    1998: "Mika Häkkinen", 1999: "Mika Häkkinen", 2000: "Michael Schumacher", 2001: "Michael Schumacher",
    2002: "Michael Schumacher", 2003: "Michael Schumacher", 2004: "Michael Schumacher", 2005: "Fernando Alonso",
    2006: "Fernando Alonso", 2007: "Kimi Räikkönen", 2008: "Lewis Hamilton", 2009: "Jenson Button",
    2010: "Sebastian Vettel", 2011: "Sebastian Vettel", 2012: "Sebastian Vettel", 2013: "Sebastian Vettel",
    2014: "Lewis Hamilton", 2015: "Lewis Hamilton", 2016: "Nico Rosberg", 2017: "Lewis Hamilton",
    2018: "Lewis Hamilton", 2019: "Lewis Hamilton", 2020: "Lewis Hamilton", 2021: "Max Verstappen",
    2022: "Max Verstappen", 2023: "Max Verstappen", 2024: "Max Verstappen",
}
# Только пилоты, закончившие карьеру: число титулов у действующих может измениться
TITLES = {
    "Michael Schumacher": 7, "Juan Manuel Fangio": 5, "Alain Prost": 4, "Sebastian Vettel": 4, "Ayrton Senna": 3,
    "Nelson Piquet": 3, "Jackie Stewart": 3, "Niki Lauda": 3, "Jack Brabham": 3, "Jim Clark": 2, "Graham Hill": 2,
    "Emerson Fittipaldi": 2, "Mika Häkkinen": 2, "Alberto Ascari": 2,
}
COUNTRY = {
    "Italy": ("Италия", "Italiya"), "United Kingdom": ("Великобритания", "Buyuk Britaniya"),
    "Belgium": ("Бельгия", "Belgiya"), "Japan": ("Япония", "Yaponiya"), "Brazil": ("Бразилия", "Braziliya"),
    "Monaco": ("Монако", "Monako"), "Singapore": ("Сингапур", "Singapur"), "UAE": ("ОАЭ", "BAA"),
    "USA": ("США", "AQSh"), "Austria": ("Австрия", "Avstriya"), "Hungary": ("Венгрия", "Vengriya"),
    "Netherlands": ("Нидерланды", "Niderlandiya"), "Spain": ("Испания", "Ispaniya"),
    "Australia": ("Австралия", "Avstraliya"), "Canada": ("Канада", "Kanada"), "Bahrain": ("Бахрейн", "Bahrayn"),
    "Saudi Arabia": ("Саудовская Аравия", "Saudiya Arabistoni"), "Qatar": ("Катар", "Qatar"),
    "Azerbaijan": ("Азербайджан", "Ozarbayjon"), "Mexico": ("Мексика", "Meksika"), "Germany": ("Германия", "Germaniya"),
    "China": ("Китай", "Xitoy"), "France": ("Франция", "Fransiya"), "Malaysia": ("Малайзия", "Malayziya"),
}
CIRCUITS = {
    "Monza": "Italy", "Silverstone": "United Kingdom", "Spa-Francorchamps": "Belgium", "Suzuka": "Japan",
    "Interlagos": "Brazil", "Circuit de Monaco": "Monaco", "Marina Bay": "Singapore", "Yas Marina": "UAE",
    "Circuit of the Americas": "USA", "Red Bull Ring": "Austria", "Hungaroring": "Hungary", "Zandvoort": "Netherlands",
    "Circuit de Barcelona-Catalunya": "Spain", "Albert Park": "Australia", "Circuit Gilles Villeneuve": "Canada",
    "Bahrain International Circuit": "Bahrain", "Jeddah Corniche Circuit": "Saudi Arabia", "Lusail": "Qatar",
    "Baku City Circuit": "Azerbaijan", "Autódromo Hermanos Rodríguez": "Mexico", "Nürburgring": "Germany",
    "Sepang": "Malaysia", "Shanghai International Circuit": "China", "Paul Ricard": "France",
}
NUMBERS = {44: "Lewis Hamilton", 33: "Max Verstappen", 16: "Charles Leclerc", 4: "Lando Norris",
           81: "Oscar Piastri", 63: "George Russell", 14: "Fernando Alonso"}


def same(text):
    return {lang: text for lang in LANGS}


def country(key):
    ru, uz = COUNTRY[key]
    return {"en": key, "ru": ru, "uz": uz}


def _q(qid, en, ru, uz, opts):
    return {"id": qid, "q": {"en": en, "ru": ru, "uz": uz}, "opts": opts}


def _names(correct, pool, rng, n=3):
    others = [p for p in pool if p != correct]
    return [correct] + rng.sample(others, n)


def _fact(qid, en, ru, uz, *opts):
    """Варианты: строка (одинакова на всех языках) или тройка (en, ru, uz)."""
    return _q(qid, en, ru, uz, [same(o) if isinstance(o, str) else dict(zip(LANGS, o)) for o in opts])


FACTS = [
    _fact("f-constr", "Which team has won the most Constructors' Championships?",
          "Какая команда выиграла больше всего Кубков конструкторов?",
          "Qaysi jamoa eng ko'p Konstruktorlar kubogini yutgan?", "Ferrari", "McLaren", "Williams", "Mercedes"),
    _fact("f-wins", "Who has the most Grand Prix wins in history?", "У кого больше всего побед в Гран-при за всю историю?",
          "Tarixda eng ko'p Gran-pri g'alabasi kimda?", "Lewis Hamilton", "Michael Schumacher", "Max Verstappen", "Sebastian Vettel"),
    _fact("f-poles", "Who holds the record for pole positions?", "Кто держит рекорд по числу поул-позиций?",
          "Pol-pozitsiyalar bo'yicha rekord kimda?", "Lewis Hamilton", "Michael Schumacher", "Ayrton Senna", "Sebastian Vettel"),
    _fact("f-first", "In which year was the first F1 World Championship season?", "В каком году прошёл первый сезон чемпионата мира Формулы 1?",
          "Formula 1 jahon chempionatining birinchi mavsumi qaysi yilda o'tgan?", "1950", "1946", "1955", "1960"),
    _fact("f-chequered", "What does the chequered flag mean?", "Что означает клетчатый флаг?", "Katakli bayroq nimani bildiradi?",
          ("End of the race or session", "Конец гонки или сессии", "Poyga yoki sessiya tugadi"),
          ("Danger on track", "Опасность на трассе", "Trassada xavf"),
          ("Pit lane closed", "Пит-лейн закрыта", "Pit-leyn yopiq"),
          ("Slippery surface", "Скользкое покрытие", "Sirpanchiq qoplama")),
    _fact("f-red", "What does the red flag mean?", "Что означает красный флаг?", "Qizil bayroq nimani bildiradi?",
          ("Session stopped", "Сессия остановлена", "Sessiya to'xtatildi"),
          ("Final lap", "Последний круг", "Oxirgi doira"),
          ("Pit lane open", "Пит-лейн открыта", "Pit-leyn ochiq"),
          ("Faster car approaching", "Приближается быстрая машина", "Tezroq mashina yaqinlashmoqda")),
    _fact("f-blue", "What does the blue flag mean?", "Что означает синий флаг?", "Ko'k bayroq nimani bildiradi?",
          ("Let a faster car pass", "Пропустите более быструю машину", "Tezroq mashinani o'tkazib yuboring"),
          ("Danger ahead", "Впереди опасность", "Oldinda xavf bor"),
          ("The race is over", "Гонка закончена", "Poyga tugadi"),
          ("Pit lane closed", "Пит-лейн закрыта", "Pit-leyn yopiq")),
    _fact("f-yellow", "What does the yellow flag mean?", "Что означает жёлтый флаг?", "Sariq bayroq nimani bildiradi?",
          ("Danger: slow down, no overtaking", "Опасность: снизить скорость, не обгонять", "Xavf: sekinlashing, quvib o'tmang"),
          ("The race is finished", "Гонка завершена", "Poyga yakunlandi"),
          ("Let a faster car pass", "Пропустите более быструю машину", "Tezroq mashinani o'tkazib yuboring"),
          ("Final lap begins", "Начинается последний круг", "Oxirgi doira boshlandi")),
    _fact("f-soft", "What colour is the soft tyre marking?", "Какого цвета маркировка мягких шин?", "Yumshoq shina belgisi qanday rangda?",
          ("Red", "Красный", "Qizil"), ("Yellow", "Жёлтый", "Sariq"), ("White", "Белый", "Oq"), ("Blue", "Синий", "Ko'k")),
    _fact("f-medium", "What colour is the medium tyre marking?", "Какого цвета маркировка средних шин?", "O'rta shina belgisi qanday rangda?",
          ("Yellow", "Жёлтый", "Sariq"), ("Red", "Красный", "Qizil"), ("White", "Белый", "Oq"), ("Green", "Зелёный", "Yashil")),
    _fact("f-hard", "What colour is the hard tyre marking?", "Какого цвета маркировка жёстких шин?", "Qattiq shina belgisi qanday rangda?",
          ("White", "Белый", "Oq"), ("Red", "Красный", "Qizil"), ("Yellow", "Жёлтый", "Sariq"), ("Blue", "Синий", "Ko'k")),
    _fact("f-inter", "Which colour marks intermediate tyres?", "Каким цветом отмечены промежуточные шины?", "Oraliq shinalar qaysi rangda belgilanadi?",
          ("Green", "Зелёный", "Yashil"), ("Blue", "Синий", "Ko'k"), ("Yellow", "Жёлтый", "Sariq"), ("Red", "Красный", "Qizil")),
    _fact("f-wet", "Which colour marks full wet tyres?", "Каким цветом отмечены дождевые шины?", "To'liq yomg'ir shinalari qaysi rangda belgilanadi?",
          ("Blue", "Синий", "Ko'k"), ("Green", "Зелёный", "Yashil"), ("White", "Белый", "Oq"), ("Red", "Красный", "Qizil")),
    _fact("f-drs", "What does DRS stand for?", "Как расшифровывается DRS?", "DRS qanday ochiladi?",
          "Drag Reduction System", "Direct Racing Speed", "Driver Radio Signal", "Dynamic Rear Suspension"),
    _fact("f-maranello", "Which team is based in Maranello, Italy?", "Какая команда базируется в Маранелло (Италия)?",
          "Qaysi jamoa Italiyaning Maranello shahrida joylashgan?", "Ferrari", "McLaren", "Red Bull Racing", "Mercedes"),
    _fact("f-woking", "Which team is based in Woking, England?", "Какая команда базируется в Уокинге (Англия)?",
          "Qaysi jamoa Angliyaning Woking shahrida joylashgan?", "McLaren", "Williams", "Ferrari", "Alpine"),
    _fact("f-mk", "Which team is based in Milton Keynes, England?", "Какая команда базируется в Милтон-Кинсе (Англия)?",
          "Qaysi jamoa Angliyaning Milton Keynes shahrida joylashgan?", "Red Bull Racing", "McLaren", "Williams", "Mercedes"),
    _fact("f-iceman", "Which driver was nicknamed “The Iceman”?", "Какого пилота называли «Человек-айсберг» (Iceman)?",
          "Qaysi pilot «Iceman» laqabini olgan?", "Kimi Räikkönen", "Mika Häkkinen", "Valtteri Bottas", "Nico Rosberg"),
    _fact("f-prof", "Which driver was nicknamed “The Professor”?", "Какого пилота называли «Профессор»?",
          "Qaysi pilot «Professor» laqabini olgan?", "Alain Prost", "Ayrton Senna", "Niki Lauda", "Nigel Mansell"),
    _fact("f-temple", "Which circuit is nicknamed the “Temple of Speed”?", "Какую трассу называют «Храмом скорости»?",
          "Qaysi trassa «Tezlik ibodatxonasi» deb ataladi?", "Monza", "Spa-Francorchamps", "Silverstone", "Suzuka"),
    _fact("f-long", "Which of these circuits is the longest?", "Какая из этих трасс самая длинная?",
          "Bu trassalardan qaysi biri eng uzun?", "Spa-Francorchamps", "Monza", "Silverstone", "Suzuka"),
    _fact("f-pit", "What is the record for the fastest F1 pit stop, roughly?", "Каков примерно рекорд самого быстрого пит-стопа в Ф1?",
          "F1dagi eng tez pit-stop rekordi taxminan qancha?",
          ("About 1.8 seconds", "Около 1,8 секунды", "Taxminan 1,8 soniya"), ("About 3.5 seconds", "Около 3,5 секунды", "Taxminan 3,5 soniya"),
          ("About 6 seconds", "Около 6 секунд", "Taxminan 6 soniya"), ("About 10 seconds", "Около 10 секунд", "Taxminan 10 soniya")),
    _fact("f-points", "How many points does a Grand Prix win give?", "Сколько очков даёт победа в Гран-при?",
          "Gran-pridagi g'alaba necha ochko beradi?", "25", "20", "15", "30"),
    _fact("f-merc", "Which team won eight Constructors' titles in a row (2014 to 2021)?",
          "Какая команда восемь раз подряд выигрывала Кубок конструкторов (2014-2021)?",
          "Qaysi jamoa ketma-ket sakkiz marta Konstruktorlar kubogini yutgan (2014-2021)?",
          "Mercedes", "Red Bull Racing", "Ferrari", "McLaren"),
    _fact("f-halo", "In which year did the halo become mandatory?", "В каком году защита Halo стала обязательной?",
          "Halo himoyasi qaysi yilda majburiy bo'lgan?", "2018", "2014", "2016", "2020"),
    _fact("f-dist", "A Grand Prix (except Monaco) must be at least how many kilometres?",
          "Какова минимальная дистанция Гран-при в километрах (кроме Монако)?",
          "Gran-pri (Monakodan tashqari) kamida necha kilometr bo'lishi kerak?", "305", "200", "400", "500"),
    _fact("f-vanwall", "Which team won the first Constructors' Championship in 1958?",
          "Какая команда выиграла первый Кубок конструкторов в 1958 году?",
          "1958-yilda birinchi Konstruktorlar kubogini qaysi jamoa yutgan?", "Vanwall", "Ferrari", "Cooper", "Lotus"),
    _fact("f-rindt", "Who is the only driver crowned champion posthumously?", "Кто единственный стал чемпионом посмертно?",
          "Vafotidan keyin chempion deb e'lon qilingan yagona pilot kim?", "Jochen Rindt", "Ayrton Senna", "Jim Clark", "Mike Hawthorn"),
    _fact("f-young", "Who is the youngest World Champion in F1 history?", "Кто самый молодой чемпион мира в истории Ф1?",
          "F1 tarixidagi eng yosh jahon chempioni kim?", "Sebastian Vettel", "Lewis Hamilton", "Max Verstappen", "Fernando Alonso"),
    _fact("f-horse", "Which team's logo is a prancing horse?", "Логотип какой команды изображает вздыбленного коня?",
          "Qaysi jamoa logotipida sakrayotgan ot tasvirlangan?", "Ferrari", "McLaren", "Williams", "Alpine"),
    _fact("f-papaya", "Which team is famous for its papaya orange colour?", "Какая команда известна оранжевым цветом «папайя»?",
          "Qaysi jamoa «papaya» to'q sariq rangi bilan mashhur?", "McLaren", "Alpine", "Haas", "Red Bull Racing"),
    _fact("f-benetton", "With which team did Michael Schumacher win his first title?", "С какой командой Михаэль Шумахер выиграл первый титул?",
          "Mixael Shumaxer birinchi unvonini qaysi jamoa bilan yutgan?", "Benetton", "Ferrari", "Jordan", "Mercedes"),
    _fact("f-ham08", "With which team did Lewis Hamilton win his first title?", "С какой командой Льюис Хэмилтон выиграл первый титул?",
          "Lyuis Xemilton birinchi unvonini qaysi jamoa bilan yutgan?", "McLaren", "Mercedes", "Ferrari", "Red Bull Racing"),
    _fact("f-alonso", "With which team did Fernando Alonso win his two titles?", "С какой командой Фернандо Алонсо выиграл два титула?",
          "Fernando Alonso ikkita unvonini qaysi jamoa bilan yutgan?", "Renault", "Ferrari", "McLaren", "Mercedes"),
]


def _generated():
    out = []
    years = sorted(CHAMPIONS)
    names = sorted(set(CHAMPIONS.values()))
    for y in years:
        rng = random.Random(f"champ{y}")
        winner = CHAMPIONS[y]
        out.append(_q(f"c-{y}", f"Who won the Formula 1 World Drivers' Championship in {y}?",
                      f"Кто стал чемпионом мира Формулы 1 в {y} году?",
                      f"{y}-yilda Formula 1 jahon chempioni kim bo'lgan?", [same(n) for n in _names(winner, names, rng)]))
    for name, n in TITLES.items():
        rng = random.Random(f"titles{name}")
        wrong = rng.sample([x for x in (1, 2, 3, 4, 5, 6, 7) if x != n], 3)
        out.append(_q(f"t-{name}", f"How many World Championship titles did {name} win?",
                      f"Сколько титулов чемпиона мира выиграл {name}?",
                      f"{name} nechta jahon chempionligini yutgan?", [same(str(x)) for x in [n] + wrong]))
    countries = sorted(set(CIRCUITS.values()))
    for circuit, c in CIRCUITS.items():
        rng = random.Random(f"circ{circuit}")
        out.append(_q(f"k-{circuit}", f"In which country is the {circuit} circuit?",
                      f"В какой стране находится трасса {circuit}?",
                      f"{circuit} trassasi qaysi davlatda joylashgan?", [country(k) for k in _names(c, countries, rng)]))
    for number, name in NUMBERS.items():
        rng = random.Random(f"num{number}")
        out.append(_q(f"n-{number}", f"Which driver races with number {number}?", f"Какой пилот выступает под номером {number}?",
                      f"Qaysi pilot {number}-raqam bilan poygalarda qatnashadi?",
                      [same(n) for n in _names(name, sorted(NUMBERS.values()), rng)]))
    # «В каком году выиграл титул X?» только для тех, кто стал чемпионом один раз
    once = [(y, n) for y, n in CHAMPIONS.items() if list(CHAMPIONS.values()).count(n) == 1]
    for y, name in once:
        rng = random.Random(f"year{y}")
        wrong = rng.sample([str(x) for x in sorted(CHAMPIONS) if x != y and x >= 1970], 3)
        out.append(_q(f"y-{name}", f"In which year did {name} become World Champion?",
                      f"В каком году {name} стал чемпионом мира?", f"{name} qaysi yilda jahon chempioni bo'lgan?",
                      [same(str(y))] + [same(w) for w in wrong]))
    return out


POOL = FACTS + _generated()
