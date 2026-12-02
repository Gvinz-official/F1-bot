"use strict";
/* Live Timing. Показывает только то, что отдал источник данных (OpenF1 через /api/live).
   Если данных нет, экран прямо об этом говорит. Ничего не имитируется. */

const LIVE_POLL_MS = 5000;
const TYRE = {
  SOFT: ["S", "#E10600"], MEDIUM: ["M", "#F5C542"], HARD: ["H", "#F5F5F5"],
  INTERMEDIATE: ["I", "#00B86B"], WET: ["W", "#3B82F6"],
};

function statusBadge(status) {
  if (status === "LIVE") return badge("live", status);
  if (status === "RED FLAG") return badge("crit", status);
  if (status === "YELLOW FLAG" || status === "SAFETY CAR" || status === "VIRTUAL SAFETY CAR") return badge("warn", status);
  return badge("", status);
}

function tyreCell(r) {
  if (!r.tyre) return dash;
  const info = TYRE[String(r.tyre).toUpperCase()];
  const age = r.tyre_age !== null && r.tyre_age !== undefined ? `<small>${esc(r.tyre_age)}</small>` : "";
  return `<span class="tyre" style="--tyre:${info ? info[1] : "var(--muted)"}"><i></i>${esc(info ? info[0] : r.tyre)}${age}</span>`;
}
function sectorCell(r) {
  return (r.sectors || []).map((c) => `<i class="sec${c ? " " + c : ""}"></i>`).join("") || dash;
}

/* значение каждой ячейки: [подпись для сравнения, html] */
function liveCells(r) {
  return {
    pos: [String(r.pos), val(r.pos)],
    gap: [String(r.gap), esc(gapText(r.gap))],
    int: [String(r.interval), esc(gapText(r.interval))],
    last: [String(r.last_lap), esc(lapTime(r.last_lap))],
    best: [String(r.best_lap), esc(lapTime(r.best_lap))],
    sec: [(r.sectors || []).join(), sectorCell(r)],
    tyre: [r.tyre + ":" + r.tyre_age, tyreCell(r)],
  };
}

function liveRowHtml(r) {
  const c = liveCells(r);
  const td = (k, cls) => `<td class="${cls || ""}" data-k="${k}" data-v="${esc(c[k][0])}">${c[k][1]}</td>`;
  return `<tr data-act="live-driver" data-n="${r.number}" tabindex="0" role="button" ${teamVar(r.code, r.color || teamColor(null))}>
    <td class="s1" data-k="pos" data-v="${esc(c.pos[0])}">${c.pos[1]}</td>
    <td class="s2 l drv"><div class="d"><span class="tc"></span><div><b>${esc(r.code)}</b><small>${esc(r.team || "#" + r.number)}</small></div></div></td>
    ${td("int")}${td("gap")}${td("last", "strong")}${td("best")}${td("sec", "c")}${td("tyre", "l")}</tr>`;
}

function liveTable(rows) {
  return `<div class="tscroll"><table class="tbl" id="live-table"><thead><tr>
    <th class="s1">${esc(t("col_pos"))}</th><th class="s2 l">${esc(t("driver"))}</th>
    <th>${esc(t("interval"))}</th><th>${esc(t("gap"))}</th><th>${esc(t("last_lap"))}</th><th>${esc(t("best_lap"))}</th>
    <th>${esc(t("sectors"))}</th><th class="l">${esc(t("tyre"))}</th></tr></thead>
    <tbody>${rows.map(liveRowHtml).join("")}</tbody></table></div>
    <div class="legend"><span><i style="background:var(--purple)"></i>${esc(t("sec_best"))}</span>
    <span><i style="background:var(--green)"></i>${esc(t("sec_pb"))}</span><span><i style="background:var(--yellow)"></i>${esc(t("sec_slow"))}</span>
    <span><i style="background:var(--text)"></i>${esc(t("sec_base"))}</span></div>`;
}

function liveHeader(d) {
  const s = d.session;
  const start = s.start ? new Date(s.start).getTime() : null;
  const end = s.end ? new Date(s.end).getTime() : null;
  const running = d.status !== "FINISHED" && start;
  const clockHtml = running
    ? `<b data-clock="${esc(s.start)}">${clock(Date.now() - start)}</b>`
    : `<b>${start && end ? clock(end - start) : dash}</b>`;
  const lap = d.lap ? (d.total_laps ? `${d.lap}/${d.total_laps}` : String(d.lap)) : dash;
  return `<section class="live-head">
    <div class="live-title"><div><h1 class="t-title" style="font-size:22px">${esc(s.country || t("live_title"))}</h1>
      <p class="t-cap">${esc([s.circuit, s.name].filter(Boolean).join(" · "))}</p></div><span id="live-badge">${statusBadge(d.status)}</span></div>
    <div class="live-meta">
      <div><b id="lv-lap">${esc(lap)}</b><span>${esc(t("lap"))}</span></div>
      <div>${clockHtml}<span>${esc(t("session_time"))}</span></div>
      <div><b id="lv-upd" data-t="${esc(d.updated_at)}">${esc(fmtTimeSec(d.updated_at))}</b><span id="lv-ago">${esc(t("updated_ago", { n: ago(d.updated_at) }))}</span></div>
    </div>
    <p class="live-foot" id="lv-foot">${d.status === "FINISHED" ? esc(t("live_last")) : ""}</p></section>`;
}
function fmtTimeSec(iso) {
  return new Intl.DateTimeFormat(locale(), { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(iso));
}

function unavailableView(reason, cal) {
  const msg = reason === "source_error" ? t("live_source_error") : t("live_no_session");
  let nxt = "";
  const race = cal && cal.races.find((r) => r.round === cal.next_round);
  const next = race && race.sessions.find((s) => new Date(s.at).getTime() > Date.now());
  if (race && next) {
    nxt = `<section class="gp"><div class="gp-top">${badge("", "UPCOMING")}<span class="t-cap">${esc(t("round", { n: race.round }))}</span></div>
      <div><h2 class="gp-name" style="font-size:22px">${esc(race.name)}</h2><p class="gp-meta">${esc(race.circuit)}</p></div>
      <div class="gp-next"><div><span class="lbl">${esc(t("upcoming_session"))}</span><span class="ses">${esc(t("s_" + next.key))}</span>
      <span class="lbl">${esc(fmtWhen(next.at))}</span></div>${countdownBlock(next.at)}</div></section>`;
  }
  return stateBox("radio_off", t("live_unavailable"), msg) + `<p class="t-cap" style="text-align:center">${esc(t("live_no_source_hint"))}</p>` + nxt;
}

/* точечное обновление: меняем только изменившиеся ячейки, весь экран не перерисовываем */
function patchLive(d) {
  S.live.rows = d.rows;
  S.live.last = d;
  const table = $("#live-table tbody");
  if (!table) return;
  const byNum = new Map($$("tr[data-n]", table).map((tr) => [tr.dataset.n, tr]));
  const wanted = new Set(d.rows.map((r) => String(r.number)));
  byNum.forEach((tr, n) => { if (!wanted.has(n)) { tr.remove(); byNum.delete(n); } });
  d.rows.forEach((r) => {
    let tr = byNum.get(String(r.number));
    if (!tr) {
      const tmp = document.createElement("tbody");
      tmp.innerHTML = liveRowHtml(r);
      tr = tmp.firstElementChild;
      table.appendChild(tr);
      byNum.set(String(r.number), tr);
      return;
    }
    const cells = liveCells(r);
    $$("td[data-k]", tr).forEach((td) => {
      const c = cells[td.dataset.k];
      if (c && td.dataset.v !== c[0]) {
        td.dataset.v = c[0];
        td.innerHTML = c[1];
        td.classList.remove("upd");
        void td.offsetWidth;
        td.classList.add("upd");
      }
    });
  });
  // порядок строк меняем только если он действительно изменился
  const order = d.rows.map((r) => String(r.number));
  const now = $$("tr[data-n]", table).map((tr) => tr.dataset.n);
  if (order.join() !== now.join()) order.forEach((n) => table.appendChild(byNum.get(n)));

  const lap = $("#lv-lap");
  if (lap) { const v = d.lap ? (d.total_laps ? `${d.lap}/${d.total_laps}` : String(d.lap)) : dash; if (lap.textContent !== v) lap.textContent = v; }
  const badgeEl = $("#live-badge");
  if (badgeEl) { const h = statusBadge(d.status); if (badgeEl.innerHTML !== h) badgeEl.innerHTML = h; }
  const upd = $("#lv-upd");
  if (upd) { upd.dataset.t = d.updated_at; upd.textContent = fmtTimeSec(d.updated_at); }
  setLiveFoot("");
}

function setLiveFoot(text) {
  const foot = $("#lv-foot");
  if (foot) foot.textContent = text;
}

function tickAgo() {
  const upd = $("#lv-upd");
  const el = $("#lv-ago");
  if (!upd || !el) return;
  const n = ago(upd.dataset.t);
  el.textContent = t("updated_ago", { n });
  const live = S.live.last && S.live.last.status !== "FINISHED";
  if (live && n > 30) setLiveFoot(t("stale"));
}

async function refreshLive(rid, wasAvailable) {
  if (document.hidden || rid !== S.renderId) return;
  try {
    const d = await api("/api/live", { timeout: 8000 });
    if (rid !== S.renderId) return;
    if (d.available && wasAvailable) return patchLive(d);
    if (d.available !== wasAvailable) return render();  // источник появился или пропал
  } catch (e) {
    if (rid === S.renderId && wasAvailable) setLiveFoot(t("stale"));
  }
}

PAGES.live = async function (rid) {
  const [liveRes, cal] = await Promise.all([api("/api/live", { timeout: 10000 }), settle(cached("/api/calendar", 60000))]);
  const calData = cal.ok ? cal.data : null;
  if (!liveRes.available) {
    if (!setView(unavailableView(liveRes.reason, calData), rid)) return;
    tick();
    S.timers.live = setInterval(() => refreshLive(rid, false), 15000);
    return;
  }
  S.live.rows = liveRes.rows;
  S.live.last = liveRes;
  const body = liveRes.rows.length ? liveTable(liveRes.rows) : emptyBox(t("no_data"));
  if (!setView(liveHeader(liveRes) + body, rid)) return;
  tick();
  S.timers.live = setInterval(() => refreshLive(rid, true), LIVE_POLL_MS);
  S.timers.ago = setInterval(tickAgo, 1000);
};

ACTIONS["live-driver"] = (el) => {
  const r = (S.live.rows || []).find((x) => String(x.number) === el.dataset.n);
  if (!r) return;
  haptic("select");
  const known = Array.from(S.drivers.values()).find((d) => d.code === r.code);
  openSheet(`<div class="hero" ${teamVar(r.code, r.color || "var(--muted)")}>
      ${avatarHtml({ code: r.code, number: r.number, team_id: r.code, color: r.color }, "lg team")}
      <div class="who"><h2 class="t-title">${esc(r.name || r.code)}</h2>
      <span class="tag"><i></i>${esc(r.team || "")} · #${esc(r.number)}</span></div></div>
    <div style="margin-top:16px">${statGrid([
      [val(r.pos), t("position")], [gapText(r.interval), t("interval")], [gapText(r.gap), t("gap")],
      [lapTime(r.last_lap), t("last_lap")], [lapTime(r.best_lap), t("best_lap")], [r.tyre ? String(r.tyre) : dash, t("tyre")],
    ])}</div>
    ${known ? `<button class="btn secondary" style="margin-top:16px" data-act="driver" data-id="${esc(known.id)}">${esc(t("profile"))}</button>` : ""}`);
};
