"use strict";
/* Админка владельца: обзор, предложения, пользователи (с рассылкой), журнал.
   Видна только тем, чей Telegram ID указан в ADMIN_IDS; сервер проверяет это сам (403 для остальных).
   Тексты только на русском: экран нужен одному человеку. */

const ADM_TABS = [["overview", "Обзор"], ["feedback", "Идеи"], ["users", "Люди"], ["log", "Журнал"]];
const ADM_LOG = { grant: "Монеты", ban: "Блокировка", unban: "Разблокировка", broadcast: "Рассылка", reply: "Ответ", feedback_read: "Прочитано" };
const admWhen = (iso) => (iso ? String(iso).slice(0, 16).replace("T", " ") : "—");
const admWho = (u) => `${esc(u.name || "?")}${u.username ? " @" + esc(u.username) : ""}`;

function admBars(series) {
  const top = Math.max(1, ...series.map((d) => d.n));
  return `<div class="adm-bars" role="img" aria-label="Новые пользователи по дням">${series.map((d) =>
    `<div class="adm-bar" title="${esc(d.day)}: ${esc(d.n)}"><i style="height:${Math.max(d.n ? 8 : 3, Math.round(100 * d.n / top))}%"></i><span>${esc(d.day.slice(8))}</span></div>`).join("")}</div>`;
}

function admLangs(langs, total) {
  const rows = Object.entries(langs).sort((a, b) => b[1] - a[1]);
  if (!rows.length) return "";
  return `<div class="adm-langs">${rows.map(([k, v]) =>
    `<div><b>${esc(k.toUpperCase())}</b><span class="adm-meter"><i style="width:${total ? Math.round(100 * v / total) : 0}%"></i></span><em>${esc(v)}</em></div>`).join("")}</div>`;
}

function admOverview(s) {
  const pending = s.feedback_new
    ? `<button class="adm-alert" data-act="adm-tab" data-v="feedback"><span><b>${esc(s.feedback_new)}</b> новых предложений ждут ответа</span>${icon("right", "chev")}</button>` : "";
  return `${pending}<section>${secHead("Сводка")}<div style="margin-top:8px">${statGrid([
      [s.users, "пользователей"], [s.active_24h, "активны за сутки"], [s.active_7d, "активны за неделю"],
      [s.new_24h, "новых за сутки"], [s.new_7d, "новых за неделю"], [s.notify_on, "с уведомлениями"]])}</div></section>
    <section>${secHead("Новые за 14 дней")}<div class="panel" style="margin-top:8px">${admBars(s.signups)}</div></section>
    <section>${secHead("Языки")}<div class="panel" style="margin-top:8px">${admLangs(s.langs, s.users)}</div></section>
    <section>${secHead("Игра")}<div style="margin-top:8px">${statGrid([
      [s.bets, "ставок"], [s.bets_open, "открытых"], [s.season_picks, "прогнозов сезона"], [s.leagues, "лиг"], [s.feedback, "предложений"], [s.banned, "заблокировано"]])}</div></section>`;
}

function admFeedback(items, status) {
  const head = seg("adm-fbfilter", [["new", "Новые"], ["read", "Закрытые"]], status);
  if (!items.length) return head + emptyBox(status === "new" ? "Новых предложений нет" : "Пока пусто");
  return head + `<div class="adm-cards">${items.map((f) => `<article class="adm-card">
    <header><b>${admWho(f)}</b><span>#${esc(f.id)} · ${esc(admWhen(f.created_at))}</span></header>
    <p>${esc(f.text)}</p>
    <footer><button class="chip" data-act="adm-reply" data-id="${esc(f.id)}" data-name="${esc(f.name || "")}">Ответить</button>
      ${f.status === "new" ? `<button class="chip" data-act="adm-read" data-id="${esc(f.id)}">Прочитано</button>` : ""}
      <button class="chip" data-act="adm-open" data-id="${esc(f.user_id)}">Профиль</button></footer></article>`).join("")}</div>`;
}

function admUserRow(u) {
  return `<button class="adm-user" data-act="adm-open" data-id="${esc(u.id)}">
    <span><b>${admWho(u)}</b><em>ID ${esc(u.id)} · ${esc(u.lang.toUpperCase())} · был(а) ${esc(admWhen(u.last_seen))}</em></span>
    <span class="adm-coins">${esc(fmt(u.coins))}</span>${u.banned ? badge("crit", "бан") : ""}</button>`;
}

function admUsers(items, sort) {
  return `<div class="adm-search"><input class="input" id="adm-q" placeholder="ID или @имя" style="font-size:16px" enterkeyhint="search">
      <button class="btn" style="flex:none;width:auto" data-act="adm-find">Найти</button></div>
    <section>${secHead("Список")}${seg("adm-sort", [["new", "Новые"], ["active", "Активные"], ["coins", "Богатые"]], sort)}
      <div class="adm-users">${items.map(admUserRow).join("") || emptyBox("Пока никого")}</div></section>
    <section>${secHead("Рассылка")}
      <div class="panel" style="margin-top:8px"><textarea class="input" id="adm-bc" rows="4" maxlength="3500" placeholder="Текст всем, у кого включены уведомления. Можно &lt;b&gt;, &lt;i&gt;, &lt;a&gt;." style="font-size:16px;width:100%"></textarea>
      <div class="adm-row"><button class="btn secondary" data-act="adm-bc-test">Себе</button>
        <button class="btn" data-act="adm-bc-preview">Далее</button></div></div></section>`;
}

function admUserSheet(u) {
  const chips = [100, 500, 1000, -100].map((n) => `<button class="chip" data-act="adm-grant" data-id="${esc(u.id)}" data-n="${n}">${n > 0 ? "+" : ""}${n}</button>`).join("");
  return `<div class="adm-sheet"><h3 class="t-section">${admWho(u)}</h3>
    <p class="t-cap">ID ${esc(u.id)} · язык ${esc(u.lang)} · серия ${esc(u.streak)}<br>с нами с ${esc(admWhen(u.created_at))} · был(а) ${esc(admWhen(u.last_seen))}<br>
      уведомления: ${u.notify ? "вкл" : "выкл"} · ${u.banned ? badge("crit", "заблокирован") : badge("ok", "активен")}</p>
    <div class="adm-balance"><b id="adm-bal">${esc(fmt(u.coins))}</b><span>монет</span></div>
    <div class="chips">${chips}</div>
    <div class="adm-row"><input class="input" id="adm-amount" inputmode="numeric" placeholder="± своя сумма" style="font-size:16px">
      <button class="btn" style="flex:none;width:auto" data-act="adm-grant" data-id="${esc(u.id)}">Выдать</button></div>
    <button class="btn secondary" style="margin-top:12px" data-act="adm-ban" data-id="${esc(u.id)}" data-banned="${u.banned ? 0 : 1}">${u.banned ? "Разблокировать" : "Заблокировать"}</button></div>`;
}

function admLog(items) {
  if (!items.length) return emptyBox("Журнал пуст");
  return `<div class="adm-log">${items.map((r) => `<div><i>${esc(admWhen(r.created_at))}</i><b>${esc(ADM_LOG[r.action] || r.action)}</b>
    <span>${esc(r.target && r.target !== "all" ? r.target : "")} ${esc((r.detail || "").slice(0, 80))}</span></div>`).join("")}</div>`;
}

PAGES.admin = async function (rid) {
  setTitle("Админка");
  const tab = S.admTab || "overview";
  let body;
  try {
    if (tab === "feedback") {
      const st = S.admFb || "new";
      body = admFeedback((await api("/api/admin/feedback?status=" + st)).items, st);
    } else if (tab === "users") {
      const sort = S.admSort || "new";
      body = admUsers((await api("/api/admin/users?sort=" + sort)).items, sort);
    } else if (tab === "log") {
      body = admLog((await api("/api/admin/log")).items);
    } else {
      body = admOverview(await api("/api/admin/stats"));
    }
  } catch (e) {
    return void setView(emptyBox(e.code === "forbidden" ? "Нет доступа" : errorMessage(e)), rid);
  }
  setView(`<div class="adm-tabs">${seg("adm-tab", ADM_TABS, tab)}</div>${body}`, rid);
};

ACTIONS["adm-tab"] = (el) => { S.admTab = el.dataset.v; haptic("select"); render(); };
ACTIONS["adm-sort"] = (el) => { S.admSort = el.dataset.v; render(); };
ACTIONS["adm-fbfilter"] = (el) => { S.admFb = el.dataset.v; render(); };

ACTIONS["adm-find"] = async () => {
  const q = (($("#adm-q") || {}).value || "").trim();
  if (!q) return;
  try {
    const d = await api("/api/admin/user?q=" + encodeURIComponent(q));
    if (!d.user) return toast("Не найден", "bad");
    openSheet(admUserSheet(d.user));
  } catch (e) { toast(errorMessage(e), "bad"); }
};
ACTIONS["adm-open"] = async (el) => {
  try {
    const d = await api("/api/admin/user?q=" + encodeURIComponent(el.dataset.id));
    if (!d.user) return toast("Не найден", "bad");
    openSheet(admUserSheet(d.user));
  } catch (e) { toast(errorMessage(e), "bad"); }
};
ACTIONS["adm-grant"] = async (el) => {
  const amount = el.dataset.n ? parseInt(el.dataset.n, 10) : parseInt(($("#adm-amount") || {}).value, 10);
  if (!Number.isInteger(amount) || amount === 0) return toast("Введите сумму", "bad");
  try {
    const r = await api("/api/admin/grant", { method: "POST", body: { user_id: Number(el.dataset.id), amount } });
    const bal = $("#adm-bal");
    if (bal) bal.textContent = fmt(r.coins);
    haptic("good");
    toast("Баланс " + fmt(r.coins), "good");
  } catch (e) { toast(e.code === "bad_request" ? "Сумма от 1 до 100000" : errorMessage(e), "bad"); }
};
ACTIONS["adm-ban"] = async (el) => {
  try {
    await api("/api/admin/ban", { method: "POST", body: { user_id: Number(el.dataset.id), banned: el.dataset.banned === "1" } });
    toast("Готово", "good");
    closeSheet();
    render();
  } catch (e) { toast(e.code === "cannot_ban_admin" ? "Владельца заблокировать нельзя" : errorMessage(e), "bad"); }
};
ACTIONS["adm-read"] = async (el) => {
  try {
    await api("/api/admin/feedback/" + encodeURIComponent(el.dataset.id) + "/read", { method: "POST", body: {} });
    render();
  } catch (e) { toast(errorMessage(e), "bad"); }
};
ACTIONS["adm-reply"] = (el) => {
  openSheet(`<div class="adm-sheet"><h3 class="t-section">Ответ${el.dataset.name ? " для " + esc(el.dataset.name) : ""}</h3>
    <textarea class="input" id="adm-reply-text" rows="5" maxlength="1000" placeholder="Текст придёт пользователю в бот" style="font-size:16px;width:100%"></textarea>
    <button class="btn" style="margin-top:12px" data-act="adm-reply-send" data-id="${esc(el.dataset.id)}">Отправить</button></div>`);
};
ACTIONS["adm-reply-send"] = async (el) => {
  const text = (($("#adm-reply-text") || {}).value || "").trim();
  if (!text) return toast("Введите текст", "bad");
  try {
    await api("/api/admin/feedback/" + encodeURIComponent(el.dataset.id) + "/reply", { method: "POST", body: { text } });
    haptic("good");
    toast("Отправлено", "good");
    closeSheet();
    render();
  } catch (e) { toast(e.code === "undeliverable" ? "Не доставлено: бот заблокирован" : errorMessage(e), "bad"); }
};

function admBcText() { return (($("#adm-bc") || {}).value || "").trim(); }
ACTIONS["adm-bc-test"] = async () => {
  const text = admBcText();
  if (!text) return toast("Введите текст", "bad");
  try {
    const r = await api("/api/admin/broadcast", { method: "POST", body: { text, test: true } });
    toast(r.sent ? "Отправил вам в чат" : "Не получилось: нажмите Start у бота", r.sent ? "good" : "bad");
  } catch (e) { toast(errorMessage(e), "bad"); }
};
ACTIONS["adm-bc-preview"] = async () => {
  const text = admBcText();
  if (!text) return toast("Введите текст", "bad");
  try {
    const r = await api("/api/admin/broadcast", { method: "POST", body: { text } });
    S.admBc = text;
    openSheet(`<div class="adm-sheet"><h3 class="t-section">Отправить рассылку?</h3>
      <div class="adm-balance"><b>${esc(fmt(r.recipients))}</b><span>получателей</span></div>
      <div class="adm-preview">${esc(text)}</div>
      <p class="fine">Получат те, у кого включены уведомления. Отменить после отправки нельзя.</p>
      <button class="btn" data-act="adm-bc-send">Отправить</button>
      <button class="btn secondary" style="margin-top:8px" data-act="close-sheet">Отмена</button></div>`);
  } catch (e) { toast(e.code === "bad_request" ? "Текст до 3500 символов" : errorMessage(e), "bad"); }
};
ACTIONS["adm-bc-send"] = async () => {
  const text = S.admBc;
  if (!text) return;
  S.admBc = null;  // забираем сразу: повторное нажатие не запустит вторую рассылку
  try {
    const r = await api("/api/admin/broadcast", { method: "POST", body: { text, confirm: true } });
    haptic("good");
    toast("Запущено для " + fmt(r.recipients), "good");
    closeSheet();
    S.admTab = "log";
    render();
  } catch (e) { toast(errorMessage(e), "bad"); }
};
ACTIONS["close-sheet"] = () => closeSheet();
