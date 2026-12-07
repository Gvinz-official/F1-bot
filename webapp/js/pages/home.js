"use strict";
/* Home: ближайший Гран-при, чемпионат, последние результаты. */

const settle = (p) => p.then((data) => ({ ok: true, data }), (err) => ({ ok: false, err }));

function activeSession(race, now) {
  return race.sessions.find((s) => now >= new Date(s.at).getTime() && now < sessionEnd(s)) || null;
}

/* Стартовые огни: за 5 суток и дальше не горит ни один, за каждые сутки до сессии загорается ещё один. */
const lightsFor = (ms) => { const d = ms / 86400000; return d >= 5 ? 0 : Math.min(5, 5 - Math.floor(d)); };
function lightsHtml(lit, go) {
  return `<div class="lights${go ? " go" : ""}" role="img" aria-label="${esc(t("lights_label", { n: lit }))}">${
    Array.from({ length: 5 }, (_, i) => `<i class="${i < lit ? "on" : ""}" style="--i:${i}"></i>`).join("")}</div>`;
}

function gpBlock(cal) {
  const race = cal.races.find((r) => r.round === cal.next_round);
  if (!race) {
    return `<section>${stateBox("cal", t("season_over"), t("season_over_sub"))}</section>`;
  }
  const now = Date.now();
  const live = activeSession(race, now);
  const next = race.sessions.find((s) => new Date(s.at).getTime() > now);
  const raceStarted = race.start && now >= new Date(race.start).getTime();
  let nextBlock = "";
  if (live || raceStarted) {
    const label = live ? t("s_" + live.key) : t("s_race");
    nextBlock = `<div class="gp-pod">${lightsHtml(5, true)}<div class="gp-ses"><b class="gp-live">${esc(label)}</b><span>${esc(t("in_progress"))}</span></div></div>
      <button class="btn" data-act="tab" data-tab="live">${esc(t("live_timing"))}${icon("right")}</button>`;
  } else if (next) {
    nextBlock = `<div class="gp-pod">${lightsHtml(lightsFor(new Date(next.at).getTime() - now), false)}
      <div class="gp-ses"><b>${esc(t("s_" + next.key))}</b><span>${esc(fmtWhen(next.at))}</span></div></div>${countdownBlock(next.at)}`;
  }
  const status = live || raceStarted ? badge("live", t("st_live")) : badge("", t("st_upcoming"));
  return `<section class="gp">
    <div class="gp-top">${status}<span class="t-cap">${esc(t("round", { n: race.round }))}</span></div>
    <h1 class="gp-name">${esc(race.name)}</h1>
    <p class="gp-meta">${esc(race.circuit)}</p>
    <p class="gp-meta">${esc(race.place)}, ${esc(race.country)} · ${esc(fmtRange(race))}</p>
    ${nextBlock}
    <button class="btn${live || raceStarted ? " secondary" : ""}" data-act="round" data-round="${race.round}">${esc(t("full_schedule"))}</button>
  </section>`;
}

function qualiSection(q, cal) {
  const race = cal.races.find((r) => r.round === cal.next_round);
  const now = Date.now();
  const qDone = race && race.sessions.some((s) => s.key === "quali" && new Date(s.at).getTime() < now);
  if (!(q && q.race && q.rows.length && q.weekend)) {
    return qDone ? `<section>${secHead(t("quali"))}<p class="notice" style="margin-top:12px">${esc(t("quali_pending"))}</p></section>` : "";
  }
  const rows = q.rows.slice(0, 5).map((r) => `<div class="row" ${teamVar(r.team_id)}>
    <span class="pos">${r.pos}</span><span class="tc"></span><span class="no">${esc(r.code)}</span>
    <span class="who"><b>${esc(r.family)}</b><span>${esc(r.team)}</span></span><span class="val soft">${esc(val(r.text))}</span></div>`).join("");
  let note = "";
  if (q.has_times === false) note = t("quali_no_times");
  else if (q.summary) note = t(q.summary.gap < 0.3 ? "quali_close" : "quali_far", { pole: q.summary.pole, p2: q.summary.p2, gap: q.summary.gap.toFixed(3) });
  return `<section>${secHead(t("quali") + ": " + q.race.name, "results-open", t("all_results"), 'data-kind="quali"')}
    <div class="list" style="margin-top:8px">${rows}</div>
    ${note ? `<p class="t-cap" style="margin-top:8px">${esc(note)}</p>` : ""}</section>`;
}

function sectionError(title, res) {
  return `<section>${secHead(title)}${stateBox("alert", "", errorMessage(res.err), retryBtn())}</section>`;
}

PAGES.home = async function (rid) {
  const [cal, last, quali, drv, teams, fav] = await Promise.all([
    settle(cached("/api/calendar", 60000)), settle(cached("/api/last", 120000)),
    settle(cached("/api/qualifying", 120000)), settle(cached("/api/standings/drivers", 90000)),
    settle(cached("/api/standings/teams", 90000)), settle(cached("/api/favorite", 20000)),
  ]);
  if (!cal.ok) throw cal.err;  // без календаря экран пустой: показываем общую ошибку
  S.calendar = cal.data;
  let html = gpBlock(cal.data) + favSection(fav.ok ? fav.data : null);
  html += qualiSection(quali.ok ? quali.data : null, cal.data);

  // чемпионат пилотов
  if (!drv.ok) html += sectionError(t("driver_champ"), drv);
  else if (drv.data.rows.length) {
    S.drivers = new Map(drv.data.rows.map((r) => [r.id, r]));
    html += `<section>${secHead(t("driver_champ"), "standings", t("full_standings"), 'data-v="drivers"')}
      <div class="list" style="margin-top:8px">${drv.data.rows.slice(0, 5).map((r) => driverRow(r)).join("")}</div></section>`;
  } else {
    html += `<section>${secHead(t("driver_champ"))}${emptyBox(t("no_standings"))}</section>`;
  }

  // кубок конструкторов
  if (!teams.ok) html += sectionError(t("team_champ"), teams);
  else if (teams.data.rows.length) {
    S.teams = new Map(teams.data.rows.map((r) => [r.id, r]));
    html += `<section>${secHead(t("team_champ"), "standings", t("full_standings"), 'data-v="teams"')}
      <div class="list" style="margin-top:8px">${teams.data.rows.slice(0, 3).map((r) => teamRow(r)).join("")}</div></section>`;
  }

  // последние результаты
  if (!last.ok) html += sectionError(t("latest_results"), last);
  else if (last.data.race) {
    const rows = last.data.rows.slice(0, 5).map((r) => `<div class="row" ${teamVar(r.team_id)}>
      <span class="pos">${val(r.pos)}</span><span class="tc"></span><span class="no">${esc(r.number || "")}</span>
      <span class="who"><b>${esc(r.name)}</b><span>${esc(r.team)}</span></span><span class="val soft">${esc(val(r.time))}</span></div>`).join("");
    html += `<section>${secHead(t("latest_results"), "results-open", t("all_results"), 'data-kind="race"')}
      <p class="t-cap" style="margin-top:4px">${esc(last.data.race.name)}</p>
      <div class="list" style="margin-top:8px">${rows}</div></section>`;
  } else {
    html += `<section>${secHead(t("latest_results"))}${emptyBox(t("no_results"))}</section>`;
  }

  html += `<section><div class="list"><button class="row" data-act="open" data-page="games">
    ${icon("game")}<span class="who"><b>${esc(t("games"))}</b><span>${esc(t("games_sub"))}</span></span>${icon("right", "chev")}</button>
    <button class="row" data-act="open" data-page="fun">${icon("game")}<span class="who"><b>${esc(t("fun_title"))}</b><span>${esc(t("fun_sub"))}</span></span>${icon("right", "chev")}</button></div></section>`;

  if (!setView(html, rid)) return;
  tick();
};

/* переходы с Home */
ACTIONS.standings = (el) => { S.gridTab = el.dataset.v; goTab("drivers"); };
ACTIONS["results-open"] = (el) => {
  const cal = S.calendar;
  const lastRace = cal && cal.races.filter((r) => r.done).pop();
  if (lastRace) S.res = { season: lastRace.season, round: lastRace.round, kind: el.dataset.kind || "race" };
  else S.res.kind = el.dataset.kind || "race";
  goTab("results");
};
