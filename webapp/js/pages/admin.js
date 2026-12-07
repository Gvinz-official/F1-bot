"use strict";
/* Админка владельца: статистика, предложения, поиск пользователя, монеты и блокировка.
   Видна только тем, чей Telegram ID указан в ADMIN_IDS; сервер проверяет это сам (403 для остальных).
   Тексты только на русском: экран нужен одному человеку. */

const adminWhen = (iso) => (iso ? String(iso).slice(0, 16).replace("T", " ") : "—");

function adminUserHtml(u) {
  if (!u) return `<p class="t-cap">Пользователь не найден.</p>`;
  return `<div class="panel" data-uid="${esc(u.id)}">
    <h3 class="t-section" style="margin-bottom:4px">${esc(u.name)}${u.username ? " @" + esc(u.username) : ""}</h3>
    <p class="t-cap">ID ${esc(u.id)} · язык ${esc(u.lang)} · монет ${esc(fmt(u.coins))} · серия ${esc(u.streak)}<br>
      с нами с ${esc(adminWhen(u.created_at))} · был(а) ${esc(adminWhen(u.last_seen))}<br>
      ${u.banned ? badge("crit", "заблокирован") : badge("ok", "активен")}</p>
    <div style="display:flex;gap:8px;margin-top:12px">
      <input class="input" id="adm-amount" inputmode="numeric" placeholder="± монеты" style="font-size:16px">
      <button class="btn" style="flex:none;width:auto" data-act="adm-grant" data-id="${esc(u.id)}">Выдать</button></div>
    <button class="btn secondary" style="margin-top:8px" data-act="adm-ban" data-id="${esc(u.id)}" data-banned="${u.banned ? 0 : 1}">${u.banned ? "Разблокировать" : "Заблокировать"}</button></div>`;
}

function adminFeedbackHtml(items) {
  if (!items.length) return emptyBox("Новых предложений нет");
  return `<div class="list" style="margin-top:8px">${items.map((f) => `<div class="row" style="align-items:flex-start;flex-direction:column;gap:6px;padding:12px 0">
    <span class="t-cap">#${esc(f.id)} · ${esc(f.name || "?")}${f.username ? " @" + esc(f.username) : ""} · ${esc(adminWhen(f.created_at))}</span>
    <span style="white-space:pre-wrap;word-break:break-word">${esc(f.text)}</span>
    <button class="link-btn" data-act="adm-read" data-id="${esc(f.id)}">Отметить прочитанным</button></div>`).join("")}</div>`;
}

PAGES.admin = async function (rid) {
  setTitle("Админка");
  let stats, fb;
  try {
    [stats, fb] = await Promise.all([api("/api/admin/stats"), api("/api/admin/feedback?status=new")]);
  } catch (e) {
    return void setView(emptyBox(e.code === "forbidden" ? "Нет доступа" : errorMessage(e)), rid);
  }
  const langs = Object.entries(stats.langs).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k.toUpperCase()} ${v}`).join(", ") || "—";
  setView(`<section>${secHead("Статистика")}<div style="margin-top:8px">${statGrid([
      [stats.users, "пользователей"], [stats.active_24h, "активны за сутки"], [stats.active_7d, "активны за неделю"],
      [stats.new_24h, "новых за сутки"], [stats.bets, "ставок"], [stats.leagues, "лиг"]])}</div>
      <p class="t-cap" style="margin-top:8px">Языки: ${esc(langs)} · уведомления включены у ${esc(stats.notify_on)} · заблокировано ${esc(stats.banned)}</p>
      <p class="fine">Рассылка и ответы на предложения: команды /broadcast и /reply в чате с ботом.</p></section>
    <section>${secHead("Предложения (" + stats.feedback_new + ")")}<div id="adm-fb">${adminFeedbackHtml(fb.items)}</div></section>
    <section>${secHead("Пользователь")}
      <div style="display:flex;gap:8px;margin-top:8px"><input class="input" id="adm-q" placeholder="ID или @имя" style="font-size:16px">
        <button class="btn" style="flex:none;width:auto" data-act="adm-find">Найти</button></div>
      <div id="adm-user" style="margin-top:12px"></div></section>`, rid);
};

ACTIONS["adm-find"] = async () => {
  const q = ($("#adm-q") || {}).value || "";
  try {
    const d = await api("/api/admin/user?q=" + encodeURIComponent(q.trim()));
    $("#adm-user").innerHTML = adminUserHtml(d.user);
  } catch (e) { toast(errorMessage(e), "bad"); }
};
ACTIONS["adm-grant"] = async (el) => {
  const amount = parseInt(($("#adm-amount") || {}).value, 10);
  if (!Number.isInteger(amount) || amount === 0) return toast("Введите сумму", "bad");
  try {
    const r = await api("/api/admin/grant", { method: "POST", body: { user_id: Number(el.dataset.id), amount } });
    toast("Готово, баланс " + fmt(r.coins), "good");
    ACTIONS["adm-find"]();
  } catch (e) { toast(e.code === "bad_request" ? "Сумма от 1 до 100000" : errorMessage(e), "bad"); }
};
ACTIONS["adm-ban"] = async (el) => {
  try {
    await api("/api/admin/ban", { method: "POST", body: { user_id: Number(el.dataset.id), banned: el.dataset.banned === "1" } });
    toast("Готово", "good");
    ACTIONS["adm-find"]();
  } catch (e) { toast(e.code === "cannot_ban_admin" ? "Владельца заблокировать нельзя" : errorMessage(e), "bad"); }
};
ACTIONS["adm-read"] = async (el) => {
  try {
    await api("/api/admin/feedback/" + encodeURIComponent(el.dataset.id) + "/read", { method: "POST", body: {} });
    render();
  } catch (e) { toast(errorMessage(e), "bad"); }
};
