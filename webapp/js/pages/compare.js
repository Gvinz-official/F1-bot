"use strict";
/* Сравнение двух пилотов + погода, трасса и пит-стопы (блоки на страницах этапа и результатов). */

/* ---------- сравнение пилотов ---------- */
const CMP_BARS = new Set(["points", "wins", "podiums", "poles", "titles", "career_wins", "career_points", "seasons"]);

function cmpValue(key, v) {
  if (v === null || v === undefined) return dash;
  return key === "pos" ? "P" + v : fmt(v);
}

function compareHtml(d) {
  let ca = teamColor(d.a.team_id), cb = teamColor(d.b.team_id);
  if (ca === cb) cb = "#8A929B";  // напарники: второй рисуем серым, чтобы стороны не сливались
  const head = (x, side) => `<div class="cmp-head ${side}" ${teamVar(x.team_id)}><span class="tc"></span>
    <b>${esc(x.name)}</b><span>${esc(x.team)}${x.number ? " · #" + esc(x.number) : ""}</span></div>`;
  const rows = d.rows.map((r) => {
    const sum = (Number(r.a) || 0) + (Number(r.b) || 0);
    const bar = CMP_BARS.has(r.key) && sum > 0 && r.a !== null && r.b !== null
      ? `<i class="cmp-bar"><s style="width:${((r.a / sum) * 100).toFixed(1)}%;background:${ca}"></s><u style="background:${cb}"></u></i>` : "";
    return `<div class="cmp-row"><b class="${r.better === "a" ? "win" : ""}">${esc(cmpValue(r.key, r.a))}</b>
      <span>${esc(t("m_" + r.key))}</span><b class="${r.better === "b" ? "win" : ""}">${esc(cmpValue(r.key, r.b))}</b>${bar}</div>`;
  }).join("");
  const h = d.h2h;
  const h2h = h && h.rounds
    ? `<section>${secHead(t("cmp_h2h"))}<p class="t-cap" style="margin:4px 0 12px">${esc(t("cmp_h2h_sub", { n: h.rounds }))}</p>
        <div class="cmp-h2h"><div><b>${h.a}</b><span>${esc(d.a.code || d.a.name)}</span></div>
          <div class="mid"><b>${h.tie}</b><span>${esc(t("cmp_tie"))}</span></div>
          <div><b>${h.b}</b><span>${esc(d.b.code || d.b.name)}</span></div></div></section>` : "";
  return `<div class="cmp-heads">${head(d.a, "a")}${head(d.b, "b")}</div>
    <section class="panel cmp">${rows || emptyBox(t("no_data"))}</section>${h2h}`;
}

PAGES.compare = async function (rid) {
  setTitle(t("cmp_title"));
  const st = await cached("/api/standings/drivers", 90000);
  const list = st.rows;
  if (list.length < 2) return void setView(emptyBox(t("no_standings")), rid);
  const ids = new Set(list.map((d) => d.id));
  if (!S.cmp || !ids.has(S.cmp.a) || !ids.has(S.cmp.b) || S.cmp.a === S.cmp.b) S.cmp = { a: list[0].id, b: list[1].id };
  const opts = (sel) => list.map((d) => `<option value="${esc(d.id)}"${d.id === sel ? " selected" : ""}>${esc(d.name)}</option>`).join("");
  const selects = `<div class="filters">
    <label class="field"><span>${esc(t("cmp_a"))}</span><select class="select" data-act="cmp-select" data-f="a">${opts(S.cmp.a)}</select></label>
    <label class="field"><span>${esc(t("cmp_b"))}</span><select class="select" data-act="cmp-select" data-f="b">${opts(S.cmp.b)}</select></label></div>`;
  let body;
  try {
    body = compareHtml(await api(`/api/compare?a=${encodeURIComponent(S.cmp.a)}&b=${encodeURIComponent(S.cmp.b)}`));
  } catch (e) { body = errorBox(e); }
  setView(`<div class="tight">${selects}</div>${body}`, rid);
};

ACTIONS["cmp-select"] = (el) => {
  const side = el.dataset.f, other = side === "a" ? "b" : "a";
  S.cmp[side] = el.value;
  if (S.cmp[other] === el.value) {  // нельзя сравнить пилота с самим собой: меняем стороны местами
    const keep = [...el.options].map((o) => o.value).find((v) => v !== el.value);
    S.cmp[other] = keep;
  }
  haptic("select");
  render();
};

/* ---------- погода и трасса на странице этапа ---------- */
const wxDay = (d) => fmtDay(d + "T12:00:00");

function weatherHtml(w) {
  if (!w) return "";
  if (w.status === "past" || w.status === "unavailable") return "";
  if (w.status === "too_early") {
    return `<section>${secHead(t("weather_title"))}<p class="t-cap" style="margin-top:8px">${esc(t("w_too_early", { date: fmtDate(w.available_from + "T12:00:00") }))}</p></section>`;
  }
  if (!w.days.length) return "";
  const rows = w.days.map((d) => `<div class="wx${d.date === w.race_date ? " race" : ""}">
    <span class="d"><b>${esc(wxDay(d.date))}</b>${d.date === w.race_date ? `<small>${esc(t("w_race_day"))}</small>` : ""}</span>
    <span class="k">${esc(t("w_" + d.kind))}</span>
    <span class="n mono">${d.tmax === null ? dash : d.tmax + "°"}<small>${d.tmin === null ? "" : " / " + d.tmin + "°"}</small></span>
    <span class="r">${d.rain === null ? "" : esc(t("w_rain_pct", { n: d.rain }))}${d.wind === null ? "" : `<small>${esc(t("w_wind", { n: d.wind }))}</small>`}</span></div>`).join("");
  return `<section>${secHead(t("weather_title"))}<div class="list" style="margin-top:8px">${rows}</div></section>`;
}

function circuitHtml(c) {
  if (!c || !c.winners || !c.winners.length) return "";
  const rows = c.winners.map((w) => `<div class="row" style="min-height:48px"><span class="no" style="width:44px;text-align:left;color:var(--text)">${esc(w.season)}</span>
    <span class="who"><b style="font-size:15px">${esc(w.driver)}</b><span>${esc(w.team)}</span></span></div>`).join("");
  return `<section>${secHead(t("circuit_winners"))}<div class="list" style="margin-top:8px">${rows}</div></section>`;
}

/* Загружаем после показа страницы: погода и история необязательны, ошибки источников их просто скрывают. */
async function loadRoundExtras(race, rid, completed) {
  const put = (html) => {
    const view = $("#view");
    if (rid !== S.renderId || !view || !html) return;
    view.insertAdjacentHTML("beforeend", html);
  };
  const [w, c] = await Promise.all([
    completed ? Promise.resolve(null) : cached(`/api/weather?round=${race.round}`, 600000).catch(() => null),
    cached(`/api/circuit?round=${race.round}`, 3600000).catch(() => null),
  ]);
  put(weatherHtml(w));
  put(circuitHtml(c));
}

/* ---------- пит-стопы в результатах гонки ---------- */
function pitHtml(d) {
  if (!d || !d.total) return `<section>${secHead(t("pit_title"))}<p class="t-cap" style="margin-top:8px">${esc(t("pit_empty"))}</p></section>`;
  const fast = d.fastest.map((f, i) => `<div class="row" style="min-height:48px"><span class="pos">${i + 1}</span>
    <span class="who"><b style="font-size:15px">${esc(f.name)}</b><span>${f.lap ? esc(t("pit_lap", { n: f.lap })) : ""}</span></span>
    <span class="val">${esc(t("pit_sec", { n: f.sec.toFixed(2) }))}</span></div>`).join("");
  const per = d.drivers.map((p) => `<div class="row" style="min-height:44px"><span class="who"><b style="font-size:15px">${esc(p.name)}</b></span>
    <span class="val soft">${esc(t("pit_stops_n", { n: p.stops }))}${p.best !== null ? " · " + esc(t("pit_sec", { n: p.best.toFixed(2) })) : ""}</span></div>`).join("");
  return `<section>${secHead(t("pit_title"))}<p class="t-cap" style="margin-top:4px">${esc(t("pit_total", { n: d.total }))}</p>
    ${fast ? `<h3 class="t-card" style="margin:12px 0 4px">${esc(t("pit_fastest"))}</h3><div class="list">${fast}</div>` : ""}
    <h3 class="t-card" style="margin:16px 0 4px">${esc(t("pit_by_driver"))}</h3><div class="list">${per}</div></section>`;
}

async function loadPitstops(season, round, rid) {
  const d = await cached(`/api/pitstops?season=${encodeURIComponent(season)}&round=${round}`, 3600000).catch(() => null);
  const view = $("#view");
  if (rid !== S.renderId || !view || d === null) return;
  view.insertAdjacentHTML("beforeend", pitHtml(d));
}
