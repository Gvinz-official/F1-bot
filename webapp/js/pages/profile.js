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
  const [me, hist, fav, ach] = await Promise.all([api("/api/me"), api("/api/bets/history"), cached("/api/favorite", 20000).catch(() => null), api("/api/achievements").catch(() => null)]);
  if (ach && ach.new && ach.new.length) toast(t("ach_new", { name: ach.new.map((k) => t("ach_" + k)).join(", ") }), "good");
  S.me = me;
  S.lang = me.lang;
  const tz = userTz() || me.tz || dash;
  const langSeg = seg("lang", [["en", "English"], ["ru", "Русский"], ["uz", "O'zbekcha"]], me.lang);
  const dots = Array.from({ length: 7 }, (_, i) => `<i class="${i < Math.min(me.streak, 7) ? "on" : ""}"></i>`).join("");
  const stat = (v, l, cls) => `<div class="pf-stat${cls ? " " + cls : ""}"><b>${esc(v)}</b><span>${esc(l)}</span></div>`;
  const html = `<section class="pf-hero"><span class="pf-avatar" aria-hidden="true">${esc((me.name || "?").slice(0, 1).toUpperCase())}</span>
      <div class="pf-id"><h1 class="pf-name nowrap">${esc(me.name)}</h1><span class="pf-sub nowrap">${esc(t("friends", { n: me.friends }))} · ${esc(tz)}</span></div></section>
    <section class="pf-stats">${stat(fmt(me.coins), t("coins"), "gold")}${stat(me.streak, t("pf_streak"))}${stat(me.best_reaction ? me.best_reaction + " ms" : dash, t("pf_reaction"))}${stat(me.friends, t("pf_friends"))}</section>
    <section class="pf-daily">
      <div class="pf-daily-top"><div><b>${esc(t("daily"))}</b><span class="t-cap">${esc(t("pf_daily_hint"))}</span></div>
        <button class="link-btn" data-act="open" data-page="games">${esc(t("games"))}${icon("right")}</button></div>
      <div class="pf-dots" aria-label="${esc(t("streak", { n: me.streak }))}">${dots}</div>
      <button class="btn ok" data-act="daily" ${me.daily_available ? "" : "disabled"}>${esc(me.daily_available ? t("daily_claim") : t("daily_done"))}</button></section>
    ${favProfile(fav)}
    ${achievementsHtml(ach)}
    <section><h2 class="t-section">${esc(t("settings"))}</h2>
      <div class="panel pf-settings">
        <div class="setting" style="flex-direction:column;align-items:stretch;gap:8px;padding:4px 0 12px"><b style="font-weight:500">${esc(t("language"))}</b>${langSeg}</div>
        <div class="setting"><div class="txt"><b>${esc(t("timezone"))}</b><span>${esc(t("timezone_sub"))}</span></div><span class="mono muted" style="font-size:13px;text-align:right">${esc(tz)}</span></div>
        <div class="setting"><div class="txt"><b>${esc(t("reminders"))}</b><span>${esc(t("reminders_sub"))}</span></div>
          <label class="switch"><input type="checkbox" data-act="notify" ${me.notify ? "checked" : ""} aria-label="${esc(t("reminders"))}"><span></span></label></div>
      </div></section>
    ${me.invite_link ? `<button class="btn btn-grad" data-act="invite">${esc(t("invite"))}</button>` : ""}
    <button class="btn secondary" data-act="share" data-kind="profile">${esc(t("share_profile"))}</button>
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
