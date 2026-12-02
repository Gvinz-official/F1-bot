"use strict";
/* Лиги с друзьями, достижения и карточки для пересылки. */

const LEAGUE_ERR = { bad_name: "lg_err_bad_name", limit: "lg_err_limit", not_found: "lg_err_not_found", full: "lg_err_full" };
const leagueError = (e) => (LEAGUE_ERR[e.code] ? t(LEAGUE_ERR[e.code]) : errorMessage(e));

async function leaguesHtml(scopeSeg) {
  const data = await api("/api/leagues");
  const rows = data.leagues.length
    ? `<div class="list">${data.leagues.map((l) => `<button class="row" data-act="open-league" data-id="${l.id}">
        <span class="who"><b>${esc(l.name)}</b><span>${esc(t("lg_players", { n: l.members }))}</span></span>${icon("right", "chev")}</button>`).join("")}</div>`
    : emptyBox(t("lg_none"));
  return `<div style="display:flex;flex-direction:column;gap:8px;margin-bottom:12px">${scopeSeg}</div>${rows}
    <div class="lg-actions"><button class="btn" data-act="league-new">${esc(t("lg_create"))}</button>
    <button class="btn secondary" data-act="league-enter">${esc(t("lg_join"))}</button></div>`;
}

PAGES.league = async function (rid, params) {
  const lg = await api(`/api/leagues/${params.id}?board=${S.board}`);
  S.league = lg;
  setTitle(lg.name);
  const boardSeg = seg("board", ["coins", "reaction"].map((k) => [k, t("board_" + k)]), S.board);
  const value = (v) => (S.board === "coins" ? fmt(v) : v + " ms");
  const rows = lg.rows.length
    ? `<div class="list">${lg.rows.map((r) => `<div class="row${r.me ? " me" : ""}">
        <span class="pos">${r.rank}</span><span class="who"><b>${esc(r.name)}</b></span><span class="val">${esc(value(r.value))}</span></div>`).join("")}</div>`
    : emptyBox(t("no_rank"));
  setView(`<section><p class="t-cap">${esc(t("lg_players", { n: lg.members }))}. ${esc(t("lg_code"))}: <b class="mono" style="color:var(--text)">${esc(lg.code)}</b></p></section>
    <div style="margin:12px 0">${boardSeg}</div>${rows}
    <div class="lg-actions">${lg.invite_link ? `<button class="btn btn-grad" data-act="league-invite">${esc(t("lg_invite"))}</button>` : ""}
    <button class="btn secondary" data-act="league-leave">${esc(t("lg_leave"))}</button></div>`, rid);
};

ACTIONS["open-league"] = (el) => push("league", { id: Number(el.dataset.id) });

ACTIONS["league-new"] = () => openSheet(`<h2 class="t-title" style="font-size:22px;margin-bottom:12px">${esc(t("lg_create"))}</h2>
  <label class="t-cap" for="lg-name" style="display:block">${esc(t("lg_name"))}</label>
  <input id="lg-name" class="input" type="text" maxlength="24" autocomplete="off" style="margin:6px 0 16px">
  <button class="btn" data-act="league-create">${esc(t("lg_create"))}</button>`);

ACTIONS["league-enter"] = () => openSheet(`<h2 class="t-title" style="font-size:22px;margin-bottom:12px">${esc(t("lg_join"))}</h2>
  <label class="t-cap" for="lg-code" style="display:block">${esc(t("lg_code"))}</label>
  <input id="lg-code" class="input" type="text" maxlength="12" autocomplete="off" autocapitalize="characters" style="margin:6px 0 16px;text-transform:uppercase">
  <button class="btn" data-act="league-join">${esc(t("lg_join"))}</button>`);

ACTIONS["league-create"] = async () => {
  try {
    const lg = await api("/api/leagues", { method: "POST", body: { name: ($("#lg-name") || {}).value || "" } });
    toast(t("lg_created"), "good");
    push("league", { id: lg.id });
  } catch (e) { toast(leagueError(e), "bad"); }
};

ACTIONS["league-join"] = async () => {
  try {
    const lg = await api("/api/leagues/join", { method: "POST", body: { code: ($("#lg-code") || {}).value || "" } });
    toast(t("lg_joined"), "good");
    push("league", { id: lg.id });
  } catch (e) { toast(leagueError(e), "bad"); }
};

ACTIONS["league-invite"] = () => {
  const lg = S.league;
  if (!lg || !lg.invite_link) return;
  const url = "https://t.me/share/url?url=" + encodeURIComponent(lg.invite_link) + "&text=" + encodeURIComponent(t("lg_invite_text", { name: lg.name }));
  if (tg && tg.openTelegramLink) tg.openTelegramLink(url); else window.open(url, "_blank");
};

ACTIONS["league-leave"] = async () => {
  const lg = S.league;
  if (!lg) return;
  const go = async () => {
    try {
      await api(`/api/leagues/${lg.id}/leave`, { method: "POST", body: {} });
      toast(t("lg_left"), "good");
      back();
    } catch (e) { toast(leagueError(e), "bad"); }
  };
  if (tg && tg.showConfirm) tg.showConfirm(t("lg_leave_q", { name: lg.name }), (yes) => { if (yes) go(); }); else go();
};

/* --- достижения --- */
function achievementsHtml(data) {
  if (!data || !data.items) return "";
  const done = data.items.filter((a) => a.earned).length;
  const cells = data.items.map((a) => {
    const prog = !a.earned && a.op === "ge" && a.target > 1 ? ` (${fmt(Math.min(a.cur || 0, a.target))}/${fmt(a.target)})` : "";
    return `<div class="ach${a.earned ? " on" : ""}"><b>${esc(t("ach_" + a.key))}</b><span>${esc(t("ach_" + a.key + "_d") + prog)}</span></div>`;
  }).join("");
  return `<section>${secHead(t("ach_title") + " " + done + "/" + data.items.length)}<div class="ach-grid" style="margin-top:8px">${cells}</div></section>`;
}

/* --- карточки для друзей: бот присылает картинку в личный чат --- */
ACTIONS.share = async (el) => {
  el.disabled = true;
  try {
    const body = { kind: el.dataset.kind };
    if (el.dataset.id) body.bet_id = Number(el.dataset.id);
    await api("/api/share", { method: "POST", body, timeout: 30000 });
    toast(t("share_sent"), "good");
  } catch (e) {
    toast(e.code === "too_fast" ? t("err_too_fast") : errorMessage(e), "bad");
  } finally { el.disabled = false; }
};
