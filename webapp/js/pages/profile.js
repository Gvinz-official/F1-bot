"use strict";
/* Профиль, настройки и уведомления. */

function betRow(b) {
  const label = b.kind === "h2h" ? `${esc(b.pick_name)} ${t("vs")} ${esc(b.opponent_name)}` : esc(b.pick_name);
  const payout = b.status === "won" ? ` +${fmt(b.payout)}` : "";
  const kind = { open: "warn", won: "ok", lost: "", void: "" }[b.status] || "";
  return `<div class="row"><span class="who"><b>${label}</b><span>${esc(t("k_" + b.kind))}, ${fmt(b.stake)} × ${b.odds.toFixed(2)}${b.race && b.status !== "open" ? ", " + esc(b.race) : ""}</span></span>
    ${badge(kind, t("bst_" + b.status) + payout)}</div>`;
}

PAGES.profile = async function (rid) {
  setTitle(t("profile"));
  const [me, hist, fav] = await Promise.all([api("/api/me"), api("/api/bets/history"), cached("/api/favorite", 20000).catch(() => null)]);
  S.me = me;
  S.lang = me.lang;
  const tz = userTz() || me.tz || dash;
  const langSeg = seg("lang", [["en", "English"], ["ru", "Русский"]], me.lang);
  const html = `<section class="profile-head"><span class="avatar"><span class="no-img">${esc((me.name || "?").slice(0, 1).toUpperCase())}</span></span>
      <div class="who" style="min-width:0"><h1 class="t-title nowrap" style="font-size:22px">${esc(me.name)}</h1>
      <span class="t-cap">${esc(t("friends", { n: me.friends }))}</span></div></section>
    <section class="panel">
      <div class="wallet"><div><span class="t-cap">${esc(t("coins"))}</span><div class="big">${esc(fmt(me.coins))}</div></div>
        <button class="link-btn" data-act="open" data-page="games">${esc(t("games"))}${icon("right")}</button></div>
      <div class="kv" style="margin-top:12px"><span>${esc(t("daily"))}</span><span class="t-cap">${esc(t("streak", { n: me.streak }))}</span></div>
      <button class="btn ok" data-act="daily" ${me.daily_available ? "" : "disabled"}>${esc(me.daily_available ? t("daily_claim") : t("daily_done"))}</button></section>
    <section><h2 class="t-section">${esc(t("settings"))}</h2>
      <div class="list" style="margin-top:8px;border-top:0">
        ${favSettings(fav)}
        <div class="setting" style="flex-direction:column;align-items:stretch;gap:8px;padding:12px 0"><b style="font-weight:500">${esc(t("language"))}</b>${langSeg}</div>
        <div class="setting"><div class="txt"><b>${esc(t("timezone"))}</b><span>${esc(t("timezone_sub"))}</span></div><span class="mono muted" style="font-size:13px;text-align:right">${esc(tz)}</span></div>
        <div class="setting"><div class="txt"><b>${esc(t("reminders"))}</b><span>${esc(t("reminders_sub"))}</span></div>
          <label class="switch"><input type="checkbox" data-act="notify" ${me.notify ? "checked" : ""} aria-label="${esc(t("reminders"))}"><span></span></label></div>
      </div></section>
    ${me.invite_link ? `<button class="btn secondary" data-act="invite">${esc(t("invite"))}</button>` : ""}
    <section>${secHead(t("bet_history"))}
      ${hist.bets.length ? `<div class="list" style="margin-top:8px">${hist.bets.map(betRow).join("")}</div>` : emptyBox(t("no_bets"))}</section>
    <p class="fine">${esc(t("virtual_note"))}</p>`;
  setView(html, rid);
};

PAGES.notifications = async function (rid) {
  setTitle(t("notifications"));
  const me = await api("/api/me");
  S.me = me;
  setView(`<section class="list" style="border-top:0"><div class="setting"><div class="txt"><b>${esc(t("reminders"))}</b><span>${esc(t("reminders_sub"))}</span></div>
      <label class="switch"><input type="checkbox" data-act="notify" ${me.notify ? "checked" : ""} aria-label="${esc(t("reminders"))}"><span></span></label></div></section>
    <p class="t-cap">${esc(t("notif_sub"))}</p>`, rid);
};

ACTIONS.open = (el) => push(el.dataset.page);
ACTIONS.lang = async (el) => {
  await api("/api/settings", { method: "POST", body: { lang: el.dataset.v } });
  S.lang = el.dataset.v;
  S.me.lang = el.dataset.v;
  document.documentElement.lang = S.lang;
  S.title = "";
  syncChrome();
  render();
};
ACTIONS.daily = async () => {
  const res = await api("/api/daily", { method: "POST", body: {} });
  toast(t("daily_got", { n: res.bonus, s: res.streak }), "good");
  render();
};
ACTIONS.invite = () => {
  const url = "https://t.me/share/url?url=" + encodeURIComponent(S.me.invite_link) + "&text=" + encodeURIComponent(t("invite_text"));
  if (tg && tg.openTelegramLink) tg.openTelegramLink(url); else window.open(url, "_blank");
};
