"use strict";
/* Titul: борьба за титул (кто ещё может стать чемпионом) и график набора очков по этапам. */

function chartSvg(prog, kind, focus) {
  const W = 360, H = 210, L = 34, R = 12, T = 12, B = 24;
  const n = prog.rounds.length;
  const maxV = Math.max(10, ...prog.series.map((s) => s.pts[s.pts.length - 1] || 0));
  const step = maxV > 200 ? 100 : maxV > 100 ? 50 : 25;
  const top = Math.ceil(maxV / step) * step;
  const x = (i) => L + ((W - L - R) * i) / Math.max(n - 1, 1);
  const y = (v) => T + (H - T - B) * (1 - v / top);
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t("chart_title"))}">`;
  for (let v = 0; v <= top; v += step) {
    svg += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="gl"/><text x="${L - 6}" y="${y(v) + 3}" text-anchor="end" class="ax">${v}</text>`;
  }
  prog.rounds.forEach((r, i) => {
    if (i === 0 || i === n - 1 || (i + 1) % 5 === 0) svg += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" class="ax">${r.round}</text>`;
  });
  const seen = {};
  prog.series.forEach((s) => {
    const tid = kind === "teams" ? s.id : s.team_id;
    const dashed = seen[tid];
    seen[tid] = true;
    const op = !focus || focus === s.id ? 1 : 0.22;
    const pts = s.pts.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
    const last = s.pts.length - 1;
    svg += `<polyline points="${pts}" fill="none" stroke="${teamColor(tid)}" stroke-width="${focus === s.id ? 3.4 : 2.2}"${dashed ? ' stroke-dasharray="5 3"' : ""} stroke-linecap="round" stroke-linejoin="round" opacity="${op}"/>`
      + `<circle cx="${x(last).toFixed(1)}" cy="${y(s.pts[last]).toFixed(1)}" r="3" fill="${teamColor(tid)}" opacity="${op}"/>`;
  });
  return svg + "</svg>";
}

function chartBlock() {
  const c = S.chartData;
  if (!c || c.prog.rounds.length < 2) return emptyBox(t("chart_empty"));
  const legend = c.prog.series.map((s) => {
    const tid = c.kind === "teams" ? s.id : s.team_id;
    return `<button class="chip" data-act="chart-focus" data-id="${esc(s.id)}" aria-pressed="${S.chartFocus === s.id}" ${teamVar(tid)}><i></i>${esc(c.kind === "teams" ? s.name : s.code)}</button>`;
  }).join("");
  return `<div class="tf-chart">${chartSvg(c.prog, c.kind, S.chartFocus)}</div><div class="tf-legend">${legend}</div>`;
}

async function titleView(rid) {
  const kind = S.titleKind || "drivers";
  const [fight, prog, pick] = await Promise.all([
    cached(`/api/title?kind=${kind}`, 60000),
    cached(`/api/progress?kind=${kind}&top=6`, 300000).catch(() => null),
    api(`/api/season-pick?kind=${kind}`).catch(() => null),
  ]);
  S.seasonPick = pick;
  S.chartData = prog ? { prog, kind } : null;
  const head = seg("grid-tab", [["drivers", t("drivers")], ["teams", t("teams")], ["title", t("title_tab")]], "title")
    + seg("title-kind", [["drivers", t("drivers")], ["teams", t("teams")]], kind);
  if (!fight.rows.length) return void setView(`<div class="tight">${head}</div>${emptyBox(t("no_standings"))}`, rid);

  const leader = fight.rows[0];
  const rem = fight.remaining;
  const alive = fight.rows.filter((r) => r.alive).length;
  const headline = fight.clinched
    ? t("title_champion", { name: leader.name })
    : t("title_leads", { name: leader.name, n: fmt(fight.lead) });
  const maxAll = Math.max(1, ...fight.rows.map((r) => r.max_possible));
  const pct = (v) => Math.min(100, Math.round((v / maxAll) * 100));
  const card = `<section class="tf-card"><div class="tf-big">${esc(headline)}</div>
      <div class="tf-meta">${esc(t("title_left", { r: rem.races, s: rem.sprints }))}</div>
      <div class="tf-pool"><span>${esc(t("title_pool", { p: rem.points }))}</span><b>${esc(t("title_alive", { n: alive }))}</b></div></section>`;
  const rows = fight.rows.map((r, i) => {
    const tid = kind === "teams" ? r.id : r.team_id;
    return `<div class="row tf-row${r.alive ? "" : " dim"}" ${teamVar(tid)}>
      <span class="pos">${i + 1}</span><span class="tc"></span>${r.code ? `<span class="no">${esc(r.code)}</span>` : ""}
      <span class="who"><b>${esc(r.name)}</b><span>${esc(r.alive ? t("title_max", { n: fmt(r.max_possible) }) : t("title_out"))}</span>
        <i class="tf-bar"><s style="width:${pct(r.max_possible)}%"></s><u style="width:${pct(r.points)}%"></u></i></span>
      <span class="val">${esc(fmt(r.points))}</span></div>`;
  }).join("");
  setView(`<div class="tight">${head}</div>${card}${seasonPickHtml(pick, kind)}
    <section>${secHead(t("title_who"))}<div class="list" style="margin-top:8px">${rows}</div><p class="fine">${esc(t("title_note"))}</p></section>
    <section>${secHead(t("chart_title"))}<div id="tf-chart" style="margin-top:8px">${chartBlock()}</div></section>`, rid);
}

/* Прогноз чемпиона сезона: без ставки, только награда за верный ответ (раньше выбрал, больше награда). */
function seasonPickHtml(p, kind) {
  if (!p) return "";
  const sub = t(kind === "teams" ? "sp_sub_teams" : "sp_sub_drivers");
  let inner;
  if (p.pick) {
    const st = { open: ["warn", t("sp_pending", { n: p.pick.reward })], won: ["ok", t("sp_won", { n: p.pick.reward })], lost: ["", t("sp_lost")] }[p.pick.status];
    inner = `<div class="sp-pick"><b>${esc(p.pick.name)}</b>${badge(st[0], st[1])}</div>`;
  } else if (p.open) {
    inner = `<p class="t-cap" style="margin-bottom:12px">${esc(t("sp_reward", { n: p.reward }))}</p>
      <button class="btn" data-act="sp-open">${esc(t("sp_choose"))}</button>`;
  } else {
    inner = `<p class="t-cap">${esc(t("sp_closed"))}</p>`;
  }
  return `<section class="panel sp"><h2 class="t-section" style="margin-bottom:2px">${esc(t("sp_title"))}</h2>
    <p class="t-cap" style="margin-bottom:12px">${esc(sub)}</p>${inner}<p class="fine" style="margin-top:12px">${esc(t("sp_note"))}</p></section>`;
}

ACTIONS["sp-open"] = () => {
  const p = S.seasonPick;
  if (!p || !p.candidates.length) return;
  const rows = p.candidates.map((c) => `<button class="row pick" data-act="sp-set" data-id="${esc(c.id)}" data-kind="${esc(p.kind)}" ${teamVar(c.team_id)}>
    ${c.code ? `<span class="no">${esc(c.code)}</span>` : '<span class="swatch"></span>'}<span class="who"><b>${esc(c.name)}</b></span>
    <span class="val soft">${esc(fmt(c.points))}</span></button>`).join("");
  openSheet(`<h2 class="t-title" style="font-size:22px;margin-bottom:4px">${esc(t("sp_choose"))}</h2>
    <p class="t-cap" style="margin-bottom:8px">${esc(t("sp_reward", { n: p.reward }))}</p><div class="list">${rows}</div>`);
};
ACTIONS["sp-set"] = async (el) => {
  try {
    await api("/api/season-pick", { method: "POST", body: { kind: el.dataset.kind, pick: el.dataset.id } });
    closeSheet();
    toast(t("sp_saved"), "good");
    render();
  } catch (e) {
    toast(e.code === "closed" ? t("sp_closed") : e.code === "duplicate" ? t("sp_err_dup") : errorMessage(e), "bad");
  }
};

ACTIONS["title-kind"] = (el) => { S.titleKind = el.dataset.v; S.chartFocus = null; haptic("select"); render(); };
ACTIONS["chart-focus"] = (el) => {
  S.chartFocus = S.chartFocus === el.dataset.id ? null : el.dataset.id;
  haptic("select");
  const box = $("#tf-chart");
  if (box) box.innerHTML = chartBlock();
};
