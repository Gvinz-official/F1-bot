"use strict";
/* Results: гонка, квалификация, спринт; фильтры по сезону, этапу и типу сессии. */

const SEASONS_BACK = 15;

function shortName(r) {
  const given = String(r.name || "").split(" ")[0];
  return given && r.family ? `${given[0]}. ${r.family}` : r.name;
}

function finBadge(kind, status) {
  if (kind === "finished") return `<span class="muted">${esc(t("fin_finished"))}</span>`;
  const map = { dnf: "warn", dns: "plain", dsq: "crit" };
  return badge(map[kind] || "", t("fin_" + kind)) + (status ? "" : "");
}

function driverCell(r) {
  return `<td class="s2 l drv" ${teamVar(r.team_id)}><div class="d"><span class="tc"></span><div>
    <b>${esc(shortName(r))}</b><small>${r.number ? "#" + esc(r.number) + " · " : ""}${esc(r.team)}</small></div></div></td>`;
}

function raceTable(rows) {
  const body = rows.map((r) => `<tr>
    <td class="s1">${val(r.pos)}</td>${driverCell(r)}
    <td class="strong">${esc(val(r.time || r.status))}</td>
    <td>${r.kind === "dns" ? dash : esc(val(r.laps))}</td>
    <td>${esc(val(r.points))}</td>
    <td class="l" style="font-family:var(--font-ui);font-size:12px">${finBadge(r.kind, r.status)}</td></tr>`).join("");
  return `<div class="tscroll"><table class="tbl"><thead><tr><th class="s1">${esc(t("col_pos"))}</th><th class="s2 l">${esc(t("driver"))}</th>
    <th>${esc(t("col_time"))}</th><th>${esc(t("col_laps"))}</th><th>${esc(t("col_pts"))}</th><th class="l">${esc(t("col_status"))}</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function qualiTable(rows) {
  const body = rows.map((r) => `<tr><td class="s1">${val(r.pos)}</td>${driverCell(r)}
    <td>${esc(val(r.q1))}</td><td>${esc(val(r.q2))}</td><td class="strong">${esc(val(r.q3))}</td></tr>`).join("");
  return `<div class="tscroll"><table class="tbl"><thead><tr><th class="s1">${esc(t("col_pos"))}</th><th class="s2 l">${esc(t("driver"))}</th>
    <th>Q1</th><th>Q2</th><th>Q3</th></tr></thead><tbody>${body}</tbody></table></div>`;
}

function filtersHtml(seasons, rounds, res) {
  const sOpts = seasons.map((y) => `<option value="${y}"${String(y) === String(res.season) ? " selected" : ""}>${y}</option>`).join("");
  const rOpts = rounds.map((r) => `<option value="${r.round}"${r.round === res.round ? " selected" : ""}>${r.round}. ${esc(r.name.replace(/ Grand Prix$/, ""))}</option>`).join("");
  return `<div class="filters">
      <label class="field" style="flex:0 0 96px"><span>${esc(t("season_label"))}</span><select class="select" data-act="res-select" data-f="season">${sOpts}</select></label>
      <label class="field"><span>${esc(t("round_label"))}</span><select class="select" data-act="res-select" data-f="round">${rOpts}</select></label></div>
    ${seg("res-kind", [["race", t("kind_race")], ["quali", t("kind_quali")], ["sprint", t("kind_sprint")]], S.res.kind)}`;
}

PAGES.results = async function (rid) {
  const cal = await cached("/api/calendar", 60000);
  S.calendar = cal;
  const curSeason = Number((cal.races[0] && cal.races[0].season) || new Date().getFullYear());
  const seasons = Array.from({ length: SEASONS_BACK }, (_, i) => curSeason - i);
  if (!S.res.season) {
    S.res.season = String(curSeason);
    const lastDone = cal.races.filter((r) => r.done).pop();
    S.res.round = lastDone ? lastDone.round : null;
  }
  const today = new Date().toISOString().slice(0, 10);
  const all = (await cached("/api/rounds?season=" + encodeURIComponent(S.res.season), 3600000)).rounds;
  const rounds = all.filter((r) => r.date <= today);
  if (!rounds.length) {
    return void setView(filtersHtml(seasons, all.slice(0, 1), S.res) + emptyBox(t("res_empty")), rid);
  }
  if (!rounds.some((r) => r.round === S.res.round)) S.res.round = rounds[rounds.length - 1].round;

  const head = filtersHtml(seasons, rounds, S.res);
  const q = `/api/results?season=${encodeURIComponent(S.res.season)}&round=${S.res.round}&kind=${S.res.kind}`;
  let body;
  try {
    const d = await cached(q, 60000);
    if (!d.race || !d.rows.length) {
      body = emptyBox(S.res.kind === "sprint" ? t("res_empty_sprint") : t("res_empty"));
    } else {
      const noTimes = S.res.kind === "quali" && d.rows.every((r) => !r.q1 && !r.q2 && !r.q3);
      body = `<p class="t-cap">${esc(d.race.name)} · ${esc(fmtDate(d.race.date))}</p>` +
        (noTimes ? `<p class="notice">${esc(t("quali_no_times"))}</p>` : "") +
        (S.res.kind === "quali" ? qualiTable(d.rows) : raceTable(d.rows));
    }
  } catch (e) {
    body = errorBox(e);
  }
  if (!setView(`<div class="tight">${head}</div>` + body, rid)) return;
  if (S.res.kind === "race" && /<table/.test(body)) loadPitstops(S.res.season, S.res.round, rid);
};

ACTIONS["res-select"] = (el) => {
  if (el.dataset.f === "season") { S.res.season = el.value; S.res.round = null; }
  else S.res.round = Number(el.value);
  haptic("select");
  render();
};
ACTIONS["res-kind"] = (el) => { S.res.kind = el.dataset.v; haptic("select"); render(); };
