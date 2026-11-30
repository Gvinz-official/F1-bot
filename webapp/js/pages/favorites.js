"use strict";
/* Любимые пилот и команда: карточка на Home, строки в профиле, выбор из списка. */

const posShort = (n) => (n === null || n === undefined ? dash : pad(n));

function favSection(f) {
  if (!f) return "";
  if (!f.driver && !f.team) {
    return `<section><button class="fav-empty" data-act="fav-open" data-kind="driver">${icon("drivers")}<span>${esc(t("fav_choose_driver"))}</span>${icon("right", "chev")}</button></section>`;
  }
  let out = "";
  if (f.driver) {
    const d = f.driver;
    const stats = [
      [posShort(d.pos), t("pos_short")], [fmt(d.points), t("pts_short")],
      [val(d.wins), t("wins")], [val(d.podiums), t("podiums")], [val(d.poles), t("poles")],
    ];
    out += `<section class="fav" data-act="driver" data-id="${esc(d.id)}" role="button" tabindex="0" ${teamVar(d.team_id)}>
      <div class="fav-top">${avatarHtml(d, "lg")}
        <div class="who"><span class="t-cap">${esc(t("fav_driver"))}</span><h2 class="fav-name nowrap">${esc(d.name)}</h2>
          <span class="fav-sub"><b class="mono">${esc(d.number || "")}</b>${esc(d.team)}</span></div>
        <button class="icon-btn" data-act="fav-open" data-kind="driver" aria-label="${esc(t("fav_driver"))}">${icon("edit")}</button></div>
      <div class="fav-stats">${stats.map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join("")}</div></section>`;
  }
  if (f.team) {
    const tm = f.team;
    out += `<section><div class="list"><button class="row" data-act="team" data-id="${esc(tm.id)}" ${teamVar(tm.id)}>
      <span class="pos">${val(tm.pos)}</span><span class="tc"></span>
      <span class="who"><b>${esc(tm.name)}</b><span>${esc(t("fav_team"))}</span></span>
      <span class="val">${esc(fmt(tm.points))}</span>${icon("right", "chev")}</button></div></section>`;
  }
  return out;
}

/* строки в настройках профиля */
function favSettings(f) {
  const row = (kind, label, name) => `<button class="setting setting-btn" data-act="fav-open" data-kind="${kind}">
    <div class="txt"><b>${esc(label)}</b><span>${esc(name)}</span></div>${icon("right", "chev")}</button>`;
  return row("driver", t("fav_driver"), f && f.driver ? f.driver.name : t("fav_none"))
    + row("team", t("fav_team"), f && f.team ? f.team.name : t("fav_none"));
}

/* выбор из списка с поиском */
function pickRows(q) {
  const p = S.picker;
  const sel = S.me[p.kind === "driver" ? "fav_driver" : "fav_team"];
  const needle = q.trim().toLowerCase();
  const rows = p.rows.filter((r) => !needle || `${r.name} ${r.team || ""} ${r.code || ""}`.toLowerCase().includes(needle));
  if (!rows.length) return emptyBox(t("no_rank"));
  const tick = (id) => (sel === id ? icon("check", "tick") : "");
  return '<div class="list">' + rows.map((r) => (p.kind === "driver"
    ? `<button class="row pick" data-act="pick-fav" data-kind="driver" data-id="${esc(r.id)}" ${teamVar(r.team_id)}>
        <span class="tc"></span><span class="no">${esc(r.number || r.code)}</span>
        <span class="who"><b>${esc(r.name)}</b><span>${esc(r.team)}</span></span>${tick(r.id)}</button>`
    : `<button class="row pick" data-act="pick-fav" data-kind="team" data-id="${esc(r.id)}" ${teamVar(r.id)}>
        <span class="swatch"></span><span class="who"><b>${esc(r.name)}</b></span>${tick(r.id)}</button>`)).join("") + "</div>";
}

async function openPicker(kind) {
  const data = await cached(kind === "driver" ? "/api/standings/drivers" : "/api/standings/teams", 90000);
  S.picker = { kind, rows: data.rows };
  const sel = S.me[kind === "driver" ? "fav_driver" : "fav_team"];
  openSheet(`<h2 class="t-section" style="margin-bottom:12px">${esc(t(kind === "driver" ? "fav_pick_driver" : "fav_pick_team"))}</h2>
    <input id="pick-search" class="input" type="search" autocomplete="off" style="font-size:16px;margin-bottom:8px;font-family:var(--font-ui)" placeholder="${esc(t(kind === "driver" ? "fav_search_driver" : "fav_search_team"))}">
    <div id="pick-list">${pickRows("")}</div>
    ${sel ? `<button class="btn secondary" data-act="fav-clear" data-kind="${kind}" style="margin-top:12px">${esc(t("fav_clear"))}</button>` : ""}`);
}

async function saveFavorite(kind, id) {
  const key = kind === "driver" ? "fav_driver" : "fav_team";
  await api("/api/settings", { method: "POST", body: { [key]: id } });
  S.me[key] = id || null;
  S.cache.delete("/api/favorite");
  closeSheet();
  toast(t("saved"), "good");
  render();
}

ACTIONS["fav-open"] = async (el) => { await openPicker(el.dataset.kind); };
ACTIONS["pick-fav"] = (el) => saveFavorite(el.dataset.kind, el.dataset.id);
ACTIONS["fav-clear"] = (el) => saveFavorite(el.dataset.kind, "");

document.addEventListener("input", (ev) => {
  if (ev.target.id === "pick-search" && S.picker) $("#pick-list").innerHTML = pickRows(ev.target.value);
});
