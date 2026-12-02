"use strict";
/* Drivers: список пилотов и команд, страницы пилота и команды. */

function driverListRow(r) {
  return `<button class="row" data-act="driver" data-id="${esc(r.id)}" ${teamVar(r.team_id)}>
    <span class="pos">${val(r.pos)}</span>${avatarHtml(r, "team")}
    <span class="who"><b>${esc(r.name)}</b><span>${esc(r.team)}${r.nat ? " · " + esc(r.nat) : ""}</span></span>
    <span class="val">${esc(fmt(r.points))}</span>${icon("right", "chev")}</button>`;
}

PAGES.drivers = async function (rid) {
  const kind = S.gridTab;
  if (kind === "title") return titleView(rid);
  const photos = S.photosReady ? Promise.race([S.photosReady, new Promise((r) => setTimeout(r, 1200))]) : null;
  const [data, drv] = await Promise.all([
    cached("/api/standings/" + kind, 90000),
    kind === "teams" ? cached("/api/standings/drivers", 90000).catch(() => ({ rows: [] })) : Promise.resolve(null),
    photos,
  ]).then((x) => [x[0], x[1]]);
  const head = seg("grid-tab", [["drivers", t("drivers")], ["teams", t("teams")], ["title", t("title_tab")]], kind);
  if (!data.rows.length) return void setView(head + emptyBox(t("no_standings")), rid);
  let rows;
  if (kind === "drivers") {
    S.drivers = new Map(data.rows.map((r) => [r.id, r]));
    rows = data.rows.map(driverListRow).join("");
  } else {
    S.teams = new Map(data.rows.map((r) => [r.id, r]));
    const byTeam = {};
    (drv.rows || []).forEach((d) => { (byTeam[d.team_id] = byTeam[d.team_id] || []).push(d.code); });
    rows = data.rows.map((r) => teamRow(r, byTeam)).join("");
  }
  const cmp = kind === "drivers" ? `<button class="btn secondary" style="margin-bottom:12px" data-act="open" data-page="compare">${esc(t("cmp_btn"))}</button>` : "";
  setView(`<div class="tight">${head}</div>${cmp}<div class="list">${rows}</div>`, rid);
};

function careerHtml(c) {
  if (!c) return "";
  const hist = (c.history || []).map((h) => `<div class="row" style="min-height:48px">
    <span class="no" style="width:44px;text-align:left;color:var(--text)">${esc(h.season)}</span>
    <span class="who"><b style="font-size:15px">${esc(h.team)}</b></span>
    <span class="val soft">${h.pos ? "P" + h.pos : dash}</span><span class="val">${esc(fmt(h.points))}</span></div>`).join("");
  return hist ? `<section>${secHead(t("history"))}<div class="list" style="margin-top:8px">${hist}</div></section>` : "";
}

PAGES.driver = async function (rid, params) {
  let base = S.drivers.get(params.id);
  if (!base) {
    try {
      const rows = (await cached("/api/standings/drivers", 90000)).rows;
      S.drivers = new Map(rows.map((r) => [r.id, r]));
      base = S.drivers.get(params.id);
    } catch (e) { /* покажем то, что вернёт карточка */ }
  }
  if (S.photosReady) await Promise.race([S.photosReady, new Promise((r) => setTimeout(r, 800))]);
  const data = await cached("/api/driver/" + encodeURIComponent(params.id), 600000).catch(() => ({ career: null, current: null }));
  const d = base || data.current;
  if (!d) return void setView(emptyBox(t("no_data")), rid);
  setTitle(d.name);
  const c = data.career;
  const skeletonVal = '<i class="sk" style="width:36px;height:20px"></i>';
  const html = `<section class="hero" ${teamVar(d.team_id)}>${avatarHtml(d, "lg team")}
      <div class="who"><h1 class="t-title">${esc(d.name)}</h1>
        <span class="tag"><i></i>${esc(d.team)}</span>
        <span class="t-cap">${[d.number ? "#" + esc(d.number) : "", esc(d.nat || "")].filter(Boolean).join(" · ")}</span></div></section>
    <section>${secHead(t("season_label") + " " + (S.calendar && S.calendar.races[0] ? S.calendar.races[0].season : ""))}
      <div style="margin-top:8px">${statGrid([[val(d.pos), t("position")], [fmt(d.points), t("points")], [d.wins, t("wins")]])}</div></section>
    <section>${secHead(t("career"))}
      <div style="margin-top:8px" id="career-stats"><div class="stats">
        <div class="stat"><b id="tot-podiums">${skeletonVal}</b><span>${esc(t("podiums"))}</span></div>
        <div class="stat"><b id="tot-poles">${skeletonVal}</b><span>${esc(t("poles"))}</span></div>
        ${c ? `<div class="stat"><b>${c.wins}</b><span>${esc(t("wins"))}</span></div>
        <div class="stat"><b>${c.titles}</b><span>${esc(t("titles"))}</span></div>
        <div class="stat"><b>${c.seasons}</b><span>${esc(t("seasons"))}</span></div>
        <div class="stat"><b>${c.best ? "P" + c.best : dash}</b><span>${esc(t("best_finish"))}</span></div>` : ""}
      </div></div></section>
    ${careerHtml(c)}`;
  if (!setView(html, rid)) return;
  // подиумы и поулы подгружаются отдельно: Jolpica считает их несколькими запросами
  cached("/api/driver/" + encodeURIComponent(params.id) + "/totals", 3600000).then((tot) => {
    if (rid !== S.renderId) return;
    const set = (id, v) => { const el = $(id); if (el) el.textContent = val(v); };
    set("#tot-podiums", tot.podiums);
    set("#tot-poles", tot.poles);
  }).catch(() => {
    if (rid !== S.renderId) return;
    ["#tot-podiums", "#tot-poles"].forEach((id) => { const el = $(id); if (el) el.textContent = dash; });
  });
};

PAGES.team = async function (rid, params) {
  let base = S.teams.get(params.id);
  const data = await cached("/api/team/" + encodeURIComponent(params.id), 600000).catch(() => ({ current: null, drivers: [], career: null }));
  base = base || data.current;
  if (!base) return void setView(emptyBox(t("no_data")), rid);
  setTitle(base.name);
  const c = data.career;
  const drivers = (data.drivers || []).map((d) => driverRow(d, { sub: d.nat })).join("");
  const html = `<section class="hero" ${teamVar(params.id)}>
      <div class="who"><h1 class="t-title">${esc(base.name)}</h1>
        <span class="tag"><i></i>${esc(base.nat || "")}</span></div></section>
    <section>${statGrid([[val(base.pos), t("position")], [fmt(base.points), t("points")], [base.wins, t("wins")]])}</section>
    ${drivers ? `<section>${secHead(t("team_drivers"))}<div class="list" style="margin-top:8px">${drivers}</div></section>` : ""}
    ${c ? `<section>${secHead(t("career"))}<div style="margin-top:8px">${statGrid([
      [c.titles, t("titles")], [c.wins, t("wins")], [c.seasons, t("seasons")], [c.best ? "P" + c.best : dash, t("best_finish")]])}</div></section>` : ""}
    ${careerHtml(c)}`;
  setView(html, rid);
};

ACTIONS["grid-tab"] = (el) => { S.gridTab = el.dataset.v; haptic("select"); render(); };
ACTIONS.driver = (el) => push("driver", { id: el.dataset.id });
ACTIONS.team = (el) => push("team", { id: el.dataset.id });
