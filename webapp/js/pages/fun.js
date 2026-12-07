"use strict";
/* Межсезонье: хаб, викторина дня, повтор гонки, «эта неделя в истории», итоги сезона. */

const hubCard = (page, title, sub, extra) => `<button class="row fun-card" data-act="open" data-page="${page}">
  <span class="who"><b>${esc(title)}</b><span>${esc(sub)}</span></span>${extra || ""}${icon("right", "chev")}</button>`;

function historyHtml(items) {
  if (!items || !items.length) return "";
  return `<section>${secHead(t("hist_title"))}<div class="list" style="margin-top:8px">${items.map((h) => `<div class="row" style="min-height:64px">
    <span class="no" style="width:48px;text-align:left;color:var(--text)">${esc(h.season)}</span>
    <span class="who"><b>${esc(h.name)}</b><span>${esc(t("hist_won"))}: ${esc(h.winner)} · ${esc(h.team)}</span></span>
    <span class="val soft">${esc(t("hist_ago", { n: h.years_ago }))}</span></div>`).join("")}</div></section>`;
}

PAGES.fun = async function (rid) {
  setTitle(t("fun_title"));
  const [fun, hist] = await Promise.all([api("/api/fun"), api("/api/history").catch(() => null)]);
  const quizSub = fun.quiz_done >= fun.quiz_total ? t("quiz_done") : t("quiz_reward", { n: fun.reward });
  setView(`<section class="list">
      ${hubCard("quiz", t("quiz_title"), quizSub, badge(fun.quiz_done >= fun.quiz_total ? "ok" : "warn", `${fun.quiz_done}/${fun.quiz_total}`))}
      ${hubCard("replay", t("rp_title"), fun.replay_left > 0 ? t("rp_sub") : t("rp_limit"), badge("plain", t("rp_left", { n: Math.max(fun.replay_left, 0) })))}
      ${hubCard("wrapped", t("wr_open"), t("wr_sub"))}</section>
    ${historyHtml(hist && hist.items)}`, rid);
};

/* ---------- викторина ---------- */
PAGES.quiz = async function (rid) {
  setTitle(t("quiz_title"));
  const d = await api("/api/quiz");
  const answered = d.questions.filter((q) => q.answer).length;
  const cards = d.questions.map((q) => {
    const opts = q.options.map((o, i) => {
      let cls = "";
      if (q.answer) cls = i === q.answer.right ? " right" : i === q.answer.choice ? " wrong" : " dim";
      return `<button class="row qz-opt${cls}" data-act="qz-pick" data-idx="${q.idx}" data-choice="${i}" ${q.answer ? "disabled" : ""}>
        <span class="who"><b>${esc(o)}</b></span></button>`;
    }).join("");
    const verdict = q.answer ? `<p class="t-cap" style="margin-top:6px">${esc(q.answer.correct ? t("quiz_ok") + " +" + q.answer.reward : t("quiz_bad"))}</p>` : "";
    return `<section class="qz"><p class="t-cap">${q.idx + 1} / ${d.questions.length}</p>
      <h2 class="t-title" style="font-size:20px;margin:4px 0 10px">${esc(q.q)}</h2><div class="list">${opts}</div>${verdict}</section>`;
  }).join("");
  setView(`<section class="tight"><p class="t-cap">${esc(t("quiz_progress", { n: answered, m: d.questions.length }))} · ${esc(t("quiz_reward", { n: d.reward }))}</p>
      ${d.done ? `<p class="notice">${esc(t("quiz_done"))} ${esc(t("quiz_earned", { n: d.earned }))}</p>` : ""}</section>${cards}
    <p class="fine">${esc(t("quiz_totals", { n: d.totals.correct }))}</p>`, rid);
};
ACTIONS["qz-pick"] = async (el) => {
  try {
    const r = await api("/api/quiz/answer", { method: "POST", body: { idx: Number(el.dataset.idx), choice: Number(el.dataset.choice) } });
    haptic(r.correct ? "good" : "bad");
    if (r.new && r.new.length) toast(t("ach_new", { name: r.new.map((k) => t("ach_" + k)).join(", ") }), "good");
    else toast(r.correct ? t("quiz_ok") + " +" + r.reward : t("quiz_bad"), r.correct ? "good" : "bad");
    render();
  } catch (e) { toast(e.code === "already_answered" ? t("quiz_done") : errorMessage(e), "bad"); render(); }
};

/* ---------- повтор гонки ---------- */
function replayView(rp) {
  if (rp.result) {
    const r = rp.result, name = (id) => (rp.drivers.find((d) => d.id === id) || {}).name || id;
    const col = (ids, hit) => ids.map((id, i) => `<div class="row"><span class="pos">${i + 1}</span><span class="who"><b>${esc(name(id))}</b></span>${hit ? (hit[i] ? badge("ok", "✓") : "") : ""}</div>`).join("");
    const actual = r.podium.map((p) => p.id);
    return `<section class="tight"><h2 class="t-title">${esc(r.exact === 3 ? t("rp_perfect") : t("rp_points", { n: r.points }))}</h2>
      <p class="t-cap">${esc(rp.race.name)} · ${esc(rp.race.season)}</p></section>
      <section>${secHead(t("rp_actual"))}<div class="list" style="margin-top:8px">${col(actual)}</div></section>
      <section>${secHead(t("rp_yours"))}<div class="list" style="margin-top:8px">${col(rp.picks, rp.picks.map((p, i) => p === actual[i]))}</div></section>
      <button class="btn" data-act="rp-new">${esc(t("rp_again"))}</button><p class="fine">${esc(t("rp_totals", { n: r.totals.points }))}</p>`;
  }
  const slot = (i) => { const id = rp.picks[i]; const d = id && rp.drivers.find((x) => x.id === id); return `<div class="rp-slot${d ? " on" : ""}"><b>P${i + 1}</b><span>${d ? esc(d.name) : "—"}</span></div>`; };
  const rows = rp.drivers.map((d) => `<button class="row" data-act="rp-pick" data-id="${esc(d.id)}" ${rp.picks.includes(d.id) ? "disabled" : ""}>
    <span class="who"><b>${esc(d.name)}</b><span>${esc(d.team)}${d.grid ? " · " + esc(t("rp_grid", { n: d.grid })) : ""}</span></span></button>`).join("");
  return `<section class="tight"><h2 class="t-title" style="font-size:22px">${esc(rp.race.name)} ${esc(rp.race.season)}</h2>
      <p class="t-cap">${esc(t("rp_hint"))}</p></section>
    <div class="rp-slots">${slot(0)}${slot(1)}${slot(2)}</div>
    <div style="display:flex;gap:8px;margin:12px 0"><button class="btn" data-act="rp-confirm" ${rp.picks.length === 3 ? "" : "disabled"}>${esc(t("rp_confirm"))}</button>
      <button class="btn secondary" style="width:auto;flex:none" data-act="rp-reset">${esc(t("rp_reset"))}</button></div>
    <div class="list">${rows}</div>`;
}

PAGES.replay = async function (rid) {
  setTitle(t("rp_title"));
  if (S.replay) return void setView(replayView(S.replay), rid);
  const fun = await api("/api/fun");
  setView(`<section class="tight"><p class="t-cap">${esc(t("rp_sub"))}</p><p class="t-cap">${esc(t("rp_left", { n: Math.max(fun.replay_left, 0) }))} · ${esc(t("rp_totals", { n: fun.totals.replay.points }))}</p></section>
    <button class="btn" data-act="rp-new" ${fun.replay_left > 0 ? "" : "disabled"}>${esc(t("rp_start"))}</button>
    ${fun.replay_left > 0 ? "" : `<p class="notice">${esc(t("rp_limit"))}</p>`}`, rid);
};
ACTIONS["rp-new"] = async (el) => {
  el.disabled = true;
  try {
    const d = await api("/api/replay/new", { method: "POST", body: {}, timeout: 30000 });
    S.replay = { token: d.token, race: d.race, drivers: d.drivers, picks: [], result: null };
  } catch (e) {
    S.replay = null;
    toast(e.code === "replay_limit" ? t("rp_limit") : e.code === "upstream" ? t("rp_unavailable") : errorMessage(e), "bad");
  }
  render();
};
ACTIONS["rp-pick"] = (el) => {
  if (S.replay && S.replay.picks.length < 3 && !S.replay.picks.includes(el.dataset.id)) S.replay.picks.push(el.dataset.id);
  haptic("select");
  render();
};
ACTIONS["rp-reset"] = () => { if (S.replay) S.replay.picks = []; render(); };
ACTIONS["rp-confirm"] = async () => {
  const rp = S.replay;
  if (!rp || rp.picks.length !== 3) return;
  try {
    rp.result = await api("/api/replay/guess", { method: "POST", body: { token: rp.token, guess: rp.picks } });
    if (rp.result.new && rp.result.new.length) toast(t("ach_new", { name: rp.result.new.map((k) => t("ach_" + k)).join(", ") }), "good");
    haptic(rp.result.exact === 3 ? "good" : "select");
  } catch (e) {
    S.replay = null;
    toast(errorMessage(e), "bad");
  }
  render();
};

/* ---------- итоги сезона ---------- */
PAGES.wrapped = async function (rid) {
  setTitle(t("wr_title"));
  const w = await api("/api/wrapped");
  S.wr = S.wr || { i: 0 };
  if (w.empty) return void setView(emptyBox(t("wr_empty")), rid);
  const b = w.bets;
  const slides = [
    `<p class="t-cap">${esc(t("wr_intro", { season: w.season }))}</p><div class="wr-big">${esc(w.name)}</div>`,
    `<p class="t-cap">${esc(t("wr_bets_title"))}</p><div class="wr-big">${b.won}/${b.settled}</div><p class="t-cap">${esc(t("wr_won_of", { n: b.won, m: b.settled }))}${b.win_rate !== null ? " · " + esc(t("wr_rate", { n: b.win_rate })) : ""}</p>`,
    `<p class="t-cap">${esc(t("wr_net"))}</p><div class="wr-big ${b.net >= 0 ? "pos" : "neg"}">${b.net >= 0 ? "+" : ""}${esc(fmt(b.net))}</div><p class="t-cap">${esc(t("wr_best"))}: ${esc(fmt(b.best_payout))}</p>`,
    `<p class="t-cap">${esc(t("wr_games"))}</p>${statGrid([[w.quiz.correct, t("wr_quiz")], [w.replay.points, t("wr_replay")], [w.achievements, t("ach_title")], [w.best_reaction ? w.best_reaction + " ms" : dash, t("pf_reaction")]])}`,
    `<p class="t-cap">${esc(t("wr_rank", { n: w.rank, m: w.players }))}</p><div class="wr-big">#${w.rank}</div><button class="btn" data-act="share" data-kind="wrapped">${esc(t("wr_share"))}</button>`,
  ];
  const i = Math.min(S.wr.i, slides.length - 1);
  const dots = slides.map((_, k) => `<i class="${k <= i ? "on" : ""}"></i>`).join("");
  setView(`<section class="wr"><div class="wr-dots">${dots}</div><div class="wr-slide">${slides[i]}</div>
    <div style="display:flex;gap:8px">${i > 0 ? `<button class="btn secondary" data-act="wr-go" data-d="-1">${esc(t("wr_back"))}</button>` : ""}
      ${i < slides.length - 1 ? `<button class="btn" data-act="wr-go" data-d="1">${esc(t("wr_next"))}</button>` : ""}</div></section>`, rid);
};
ACTIONS["wr-go"] = (el) => { S.wr.i = Math.max(0, (S.wr.i || 0) + Number(el.dataset.d)); haptic("select"); render(); };
