"""O'zbekcha (lotin) matnlar. Kalitlar bot/i18n.py dagi inglizcha matnlar bilan bir xil."""
LINE = "━━━━━━━━━━━━━━━━━━"

UZ = {
    "start": (
        "🏎️ <b>F1 TRACKER'GA XUSH KELIBSIZ!</b> 🏁\n\n"
        "Formula 1 bo'yicha yordamchingiz, to'g'ridan-to'g'ri Telegram ichida.\n\n"
        "🏆 <b>BU YERDA NIMA BOR?</b>\n\n"
        "🗓 Mavsum kalendari va poygagacha jonli sanoq\n"
        "🏁 Poyga natijalari va chempionat jadvallari\n"
        "🏎 Pilotlar va jamoalar kartochkalari, karyera statistikasi\n"
        "🎮 Mini-o'yinlar: poygaga virtual tangalar bilan stavka, duellar, reaksiya testi\n"
        "🔔 Kvalifikatsiya va poygadan oldin eslatmalar\n\n"
        f"{LINE}\n\n"
        "🚦 Boshlash uchun <b>Ilovani ochish</b> tugmasini bosing.\n"
        "💡 /help — barcha buyruqlar"
    ),
    "help": (
        "🏎️ <b>F1 TRACKER | BUYRUQLAR MARKAZI</b>\n\n"
        "📡 <b>UMUMIY</b>\n\n"
        "🏁 /start — F1 Tracker'ni ishga tushirish\n"
        "🎮 /app — Mini-ilovani ochish\n"
        "📋 /menu — Bosh menyu\n"
        "🌐 /lang — Tilni o'zgartirish\n"
        "🔔 /notify — Eslatmalarni yoqish/o'chirish\n"
        "📖 /help — Ushbu xabar\n"
        "ℹ️ /about — Bot haqida\n\n"
        f"{LINE}\n\n"
        "🏆 <b>POYGALARNI KUZATING</b>\n\n"
        "🗓 /next — Keyingi Gran-pri jadvali\n"
        "🏁 /results — Oxirgi poyga natijalari\n"
        "⏱ /quali — Kvalifikatsiya natijalari\n"
        "📅 /calendar — Kalendarni telefonga qo'shish\n"
        "🏎️ /standings — Pilotlar chempionati\n"
        "🏗 /constructors — Konstruktorlar kubogi\n"
        "👤 /driver &lt;familiya&gt; — Pilot kartochkasi, masalan /driver norris\n\n"
        f"{LINE}\n\n"
        "🚦 <b>HAR BIR SONIYA MUHIM.</b>"
    ),
    "about": (
        "🏎️ <b>F1 TRACKER HAQIDA</b>\n\n"
        f"{LINE}\n\n"
        "F1 Tracker Formula 1 ni qo'lingizga olib keladi: jadval, natijalar, "
        "chempionat jadvallari va o'yinli mini-ilova.\n\n"
        "🪙 O'yinlardagi tangalar virtual. Haqiqiy pul, to'lovlar va pul yechib olish yo'q. O'yinlar faqat o'yin-kulgi uchun va qimorga chaqirmaydi. 18+.\n\n"
        f"{LINE}\n\n"
        "<i>Every Lap. Every Second. Every Race.</i>"
    ),
    "menu_title": "🏎 Bosh menyu",
    "btn_next": "🏁 Keyingi poyga",
    "btn_results": "🏆 Natijalar",
    "btn_standings": "📊 Jadvallar",
    "btn_drivers": "🏎 Pilotlar",
    "btn_constructors": "🏗 Jamoalar",
    "btn_back": "⬅ Orqaga",
    "btn_quali": "⏱ Kvalifikatsiya",
    "quali_title": "🏁 <b>Natijalar: Kvalifikatsiya</b> · {race}",
    "quali_protocol": "Yakuniy protokol",
    "quali_img_title": "Kvalifikatsiya natijalari",
    "quali_main": "Asosiysi",
    "quali_close": "{pole} pole oldi, {p2} atigi {gap} soniya ortda",
    "quali_far": "{pole} pole oldi, {p2} dan {gap} soniya oldinda",
    "quali_empty": "⏱ Kvalifikatsiya natijalari hali yo'q!",
    "quali_no_times": "⏳ Ma'lumot manbasi aylanish vaqtlarini hali e'lon qilmadi. Ular keyinroq paydo bo'ladi.",
    "res_pole": "Pole",
    "res_winner": "G'olib",
    "res_best_lap": "Eng yaxshi aylanish",
    "btn_quali_card": "🖼 Rasm ko'rinishida",
    "ics_round": "{n}-bosqich",
    "ics_soon": "{session} {m} daqiqadan keyin boshlanadi",
    "btn_calendar_file": "📅 Kalendar faylini ochish",
    "calendar_info": (
        "📅 <b>Poygalar kalendari</b>\n\n"
        "Mavsumning barcha sessiyalari, boshlanishidan 30 daqiqa oldin eslatma bilan.\n\n"
        "<b>Obuna bo'lish (o'zi yangilanadi):</b>\n"
        "• Google Kalendar → Boshqa kalendarlar → URL orqali\n"
        "• iPhone → Sozlamalar → Kalendar → Hisoblar → Obunali kalendar qo'shish\n\n"
        "Havola:\n<code>{url}</code>"
    ),
    "fav_quali_pole": "⭐ <b>{name}</b> pole-pozitsiyani egalladi!{time}",
    "fav_q3_gap": "poledan {gap}",
    "fav_out_q2": "Q2 da to'xtadi",
    "fav_out_q1": "Q1 da to'xtadi",
    "fav_quali": "⭐ <b>{name}</b> kvalifikatsiyada P{pos} o'rinni oldi{detail}",
    "fav_dnf": "⚠️ <b>{name}</b> poygani tugatmadi: {status}",
    "fav_win": "🏆 <b>{name}</b> poygada g'olib bo'ldi!{points}",
    "fav_pts": " · +{pts} ochko",
    "fav_start": " (P{grid} dan startladi{delta})",
    "fav_start_pit": " (pit-leyndan startladi)",
    "fav_race": "{medal} <b>{name}</b> P{pos} o'rinda marraga keldi{start}{points}",
    "btn_app": "🎮 Ilovani ochish",
    "standings_choose": "⚡ Toifani tanlang:",
    "drivers_title": "🏎 <b>Pilotlar chempionati</b>",
    "constructors_title": "🏗 <b>Konstruktorlar kubogi</b>",
    "wins": "g'alaba",
    "waiting_season": "📅 Mavsum hali boshlanmadi!",
    "results_empty": "🏁 Poyga natijalari hali yo'q!",
    "next_waiting": "🏁 Keyingi mavsumni kutamiz!",
    "next_text": (
        "🏁 <b>{race}</b>\n\n📍 <b>Joy:</b> {place}, {country}\n"
        "⏱ <b>Kvalifikatsiya:</b> {quali} ({tz})\n🏎 <b>Poyga:</b> {race_time} ({tz})"
    ),
    "unknown": "Noma'lum",
    "driver_usage": "Foydalanish: /driver &lt;familiya&gt;, masalan: /driver norris",
    "driver_not_found": "Pilot topilmadi: {query}",
    "driver_many": "Bir nechta pilot mos keldi, aniqroq yozing:",
    "driver_too_long": "Bunday uzun familiyali pilot yo'q",
    "driver_card": (
        "🏎 <b>{name}</b> ({code})\nMillati: <b>{nat}</b>\nJamoa: <b>{team}</b>\nStatistika:\n"
        "  O'rin — <b>{pos}</b>\n  G'alabalar — <b>{wins}</b>\n  Ochkolar — <b>{points}</b>"
    ),
    "lang_choose": "🌐 Tilni tanlang:",
    "lang_set": "✅ Til o'zbekchaga o'zgartirildi.",
    "notify_on": "🔔 Eslatmalar yoqildi. Kvalifikatsiya va poygadan oldin yozaman.",
    "notify_off": "🔕 Eslatmalar o'chirildi.",
    "app_open": "🎮 F1 mini-ilovasini ochish:",
    "app_unavailable": "Mini-ilova hali sozlanmagan. .env faylida WEBAPP_URL ni ko'rsating.",
    "ref_joined": "🤝 Endi siz va <b>{name}</b> do'stsiz! Har biringizga +{coins} 🪙.",
    "league_joined": "🏁 Siz <b>{name}</b> ligasiga qo'shildingiz. Jadvalni ko'rish uchun ilovani oching.",
    "league_failed": "Ligaga qo'shilib bo'lmadi: kod noto'g'ri, liga to'lgan yoki siz allaqachon juda ko'p ligadasiz.",
    "session_fp1": "1-mashq",
    "session_fp2": "2-mashq",
    "session_fp3": "3-mashq",
    "session_sprint_quali": "Sprint kvalifikatsiyasi",
    "session_sprint": "Sprint",
    "session_quali": "Kvalifikatsiya",
    "session_race": "Poyga",
    "notif_soon": "⏰ <b>{session}</b> 1 soatdan keyin boshlanadi!\n🏁 {race}\n🕒 {time} ({tz})",
    "notif_live": "🚦 <b>{session}</b> hozir boshlanmoqda!\n🏁 {race}",
    "notif_results": "🏁 <b>{race}</b> — natijalar tayyor!\n\n🥇 {p1}\n🥈 {p2}\n🥉 {p3}",
    "kind_winner": "g'olib",
    "kind_podium": "podium",
    "kind_pole": "pole",
    "kind_h2h": "duel",
    "bet_won": "✅ <b>{race}</b>: {pick} ga qo'ygan stavkangiz ({kind}) yutdi! +{payout} 🪙",
    "bet_lost": "❌ <b>{race}</b>: {pick} ga qo'ygan stavkangiz ({kind}) o'ynamadi. −{stake} 🪙",
    "bet_void": "↩️ <b>{race}</b>: {pick} ga qo'ygan stavkangiz ({kind}) qaytarildi (+{stake} 🪙).",
    "season_title_drivers": "Pilotlar chempionati",
    "season_title_teams": "Konstruktorlar kubogi",
    "season_pick_won": "🏆 Mavsum bashoratingiz amalga oshdi! {kind}: <b>{pick}</b>. +{reward} 🪙",
    "season_pick_lost": "🏁 Mavsum yakunlandi. {kind}: siz <b>{pick}</b> ni tanlagansiz, chempion: <b>{champion}</b>. Yangi mavsumda ko'rishamiz!",
}
