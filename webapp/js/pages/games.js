"use strict";
/* Игры на виртуальные монеты: ставки, дуэли, «Огни погасли», рейтинги. Логика перенесена без изменений. */

const disclaimerHtml = () => `<aside class="disclaimer" role="note"><b>${esc(t("disc_title"))}</b><span>${esc(t("disc_text"))}</span></aside>`;

const walletHtml = () => `<div class="wallet"><span class="t-cap">${esc(t("coins"))}</span><span class="big">${esc(fmt(S.me.coins))}</span></div>`;

PAGES.games = async function (rid) {
  setTitle(t("games"));
  Object.assign(S.me, await api("/api/me"));
  const tabs = ["bets", "duels", "start", "top"];
  const head = seg("play-tab", tabs.map((k) => [k, t(k)]), S.playTab);
  let body = "";
  if (S.playTab === "bets" || S.playTab === "duels") body = disclaimerHtml() + (await playBetsHtml());
  else if (S.playTab === "start") body = reactionHtml();
  else body = await topHtml();
  if (!setView(`<div class="tight">${walletHtml()}</div><div class="tight">${head}</div><div>${body}</div><p class="fine">${esc(t("virtual_note"))}</p>`, rid)) return;
  tick();
};

async function playBetsHtml() {
  const data = await api("/api/markets");
  S.me.coins = data.coins;
  if (!data.race) return emptyBox(t("no_race_bets"));
  const mine = data.my_bets;
  S.markets = data.markets;
  const head = data.open
    ? `<p class="notice">${esc(data.race.name)}. ${esc(t("closes_in", { t: "" }))}<span class="mono" data-cd="${esc(data.closes_at)}">…</span></p>`
    : `<p class="notice">${esc(data.race.name)}. ${esc(t("closed"))}</p>`;
  let body = "";
  if (S.playTab === "bets") {
    const kinds = ["winner", "podium", "pole"];
    const chips = `<div class="chips">${kinds.map((k) =>
      `<button class="chip" data-act="market" data-v="${k}" aria-pressed="${S.market === k}">${esc(t("k_" + k))}</button>`).join("")}</div>`;
    const placed = mine.find((b) => b.kind === S.market);
    const list = data.markets[S.market].slice().sort((a, b) => a.odds - b.odds).map((e) => `
      <button class="row" data-act="pick" data-kind="${S.market}" data-id="${esc(e.id)}" ${teamVar(e.team_id)} ${data.open && !placed ? "" : "disabled"}>
        <span class="tc"></span><span class="no" style="width:36px;color:var(--text)">${esc(e.code)}</span>
        <span class="who"><b>${esc(e.name)}</b><span>${esc(e.team)}</span></span><span class="odds">${e.odds.toFixed(2)}</span></button>`).join("");
    body = chips + `<p class="t-cap" style="margin:12px 0 8px">${esc(t("k_" + S.market + "_hint"))}</p>` +
      (placed ? `<p class="notice" style="margin-bottom:8px">${esc(t("already_bet", { k: t("k_" + S.market) }))}</p>` : "") +
      `<div class="list">${list}</div>`;
  } else {
    const mineH2h = mine.filter((b) => b.kind === "h2h");
    body = `<p class="t-cap" style="margin-bottom:8px">${esc(t("duel_hint"))}</p>` + data.markets.h2h.map((m) => {
      const taken = mineH2h.find((b) => b.pick === m.a.id || b.pick === m.b.id);
      const btn = (e) => `<button data-act="pick" data-kind="h2h" data-id="${esc(e.id)}" data-ref="${esc(m.team_id)}"
        aria-pressed="${!!taken && taken.pick === e.id}" ${data.open && !taken ? "" : "disabled"} ${teamVar(m.team_id)}>
        <b>${esc(e.code)}</b><span>${esc(e.name)}</span><span class="odds">${e.odds.toFixed(2)}</span></button>`;
      return `<div class="panel" style="margin-bottom:8px;padding:12px"><b class="sport">${esc(m.team)}</b><div class="duel">${btn(m.a)}${btn(m.b)}</div></div>`;
    }).join("");
  }
  const mineHtml = mine.length ? `<section style="margin-top:24px"><h2 class="t-section">${esc(t("your_bets"))}</h2><div class="list" style="margin-top:8px">${mine.map(betRow).join("")}</div>
    <div class="chips" style="margin-top:8px">${mine.map((b) => `<button class="chip" data-act="share" data-kind="bet" data-id="${b.id}">${esc(t("share"))}: ${esc(b.pick_name)}</button>`).join("")}</div></section>` : "";
  return head + `<div style="margin-top:12px">${body}</div>` + mineHtml;
}

/* --- окно ставки --- */
function findSelection(kind, id, ref) {
  if (kind === "h2h") {
    const m = S.markets.h2h.find((x) => x.team_id === ref);
    if (!m) return null;
    const own = id === m.a.id ? m.a : m.b;
    const other = id === m.a.id ? m.b : m.a;
    return { kind, pick: id, ref, odds: own.odds, label: `${own.name} ${t("vs")} ${other.name}` };
  }
  const e = S.markets[kind].find((x) => x.id === id);
  return e ? { kind, pick: id, ref: "", odds: e.odds, label: e.name } : null;
}

function stakeSheet() {
  const s = S.stake;
  const lim = S.me.limits;
  const max = Math.min(lim.max_bet, S.me.coins);
  if (max < lim.min_bet) {
    return `<h2 class="t-title" style="font-size:22px">${esc(s.label)}</h2><p class="notice" style="margin:12px 0">${esc(t("low_coins"))}</p>
      <button class="btn secondary" data-act="close-sheet">${esc(t("close"))}</button>`;
  }
  const amounts = [25, 50, 100, 250, 500].filter((a) => a >= lim.min_bet && a <= max);
  return `<p class="t-cap">${esc(t("k_" + s.kind))}, ${esc(t("odds"))} <span class="mono">${s.odds.toFixed(2)}</span></p>
    <h2 class="t-title" style="font-size:22px;margin:4px 0 12px">${esc(s.label)}</h2>
    <div class="chips">${amounts.map((a) => `<button class="chip" data-act="stake-chip" data-v="${a}" aria-pressed="${s.amount === a}">${a}</button>`).join("")}</div>
    <label class="t-cap" for="stake-input" style="display:block;margin-top:12px">${esc(t("stake"))} (${lim.min_bet}–${max})</label>
    <input id="stake-input" class="input" type="number" inputmode="numeric" min="${lim.min_bet}" max="${max}" value="${s.amount}" style="margin:6px 0 12px">
    <p class="t-cap" style="margin-bottom:12px">${esc(t("payout"))}: <b id="payout-preview" class="mono" style="color:var(--text)">${esc(fmt(Math.floor(s.amount * s.odds)))}</b></p>
    <p class="fine disc-short" style="margin-bottom:12px">${esc(t("disc_short"))}</p>
    <button class="btn" data-act="place-bet" id="place-btn">${esc(t("place_bet"))}</button>`;
}

function updateStakePreview() {
  const s = S.stake;
  if (!s) return;
  const input = $("#stake-input");
  const v = parseInt(input ? input.value : s.amount, 10) || 0;
  s.amount = v;
  const out = $("#payout-preview");
  if (out) out.textContent = fmt(Math.floor(v * s.odds));
  $$('[data-act="stake-chip"]').forEach((c) => c.setAttribute("aria-pressed", String(Number(c.dataset.v) === v)));
}

async function placeBet() {
  const s = S.stake;
  if (!s) return;
  const lim = S.me.limits;
  const amount = parseInt(s.amount, 10);
  if (!(amount >= lim.min_bet && amount <= Math.min(lim.max_bet, S.me.coins))) return toast(t("bet_funds"), "bad");
  const btn = $("#place-btn");
  if (btn) btn.disabled = true;
  try {
    const res = await api("/api/bets", { method: "POST", body: { kind: s.kind, pick: s.pick, ref: s.ref, stake: amount } });
    S.me.coins = res.coins;
    closeSheet();
    toast(t("bet_placed"), "good");
    render();
  } catch (e) {
    if (btn) btn.disabled = false;
    const map = { closed: "bet_closed", duplicate: "bet_dup", no_funds: "bet_funds", bad_pick: "bet_bad", bad_stake: "bet_funds" };
    toast(t(map[e.code] || "loading_err"), "bad");
    if (e.code === "closed" || e.code === "duplicate") { closeSheet(); render(); }
  }
}

/* --- игра «Огни погасли» --- */
function gantry(on) {
  const cols = Array.from({ length: 5 }, (_, i) => `<b class="col${i < on ? " on" : ""}"><i></i><i></i></b>`).join("");
  return `<div class="gantry" aria-hidden="true">${cols}</div>`;
}
function setGantry(on) { $$(".gantry .col").forEach((el, i) => el.classList.toggle("on", i < on)); }

function reactionHtml() {
  const r = S.react || (S.react = { phase: "idle", msg: "", cls: "", time: "", timers: [] });
  const best = S.me.best_reaction ? t("react_best", { n: S.me.best_reaction }) : "";
  const label = r.phase === "idle" ? t("react_start") : r.phase === "go" ? t("react_tap") : t("react_wait");
  return `<div class="react panel">${gantry(r.phase === "idle" ? 0 : 5)}
    <div class="time" id="r-time">${esc(r.time)}</div>
    <p class="msg ${r.cls}" id="r-msg">${esc(r.msg || t("react_intro"))}</p>
    <button class="btn${r.phase === "lights" || r.phase === "hold" ? " armed" : r.phase === "go" ? " now" : ""}" id="go-btn" data-act="react">${esc(label)}</button>
    <p class="fine" id="r-meta">${esc([best, t("react_runs", { n: S.me.plays_left })].filter(Boolean).join(". "))}</p>
    <button class="link-btn" id="r-share" data-act="share" data-kind="reaction" ${S.me.best_reaction ? "" : "hidden"}>${esc(t("share_reaction"))}</button></div>`;
}

function reactUi(patch) {
  const r = S.react;
  Object.assign(r, patch);
  const btn = $("#go-btn");
  if (!btn) return;
  btn.className = "btn" + (r.phase === "lights" || r.phase === "hold" ? " armed" : r.phase === "go" ? " now" : "");
  btn.textContent = r.phase === "idle" ? t("react_start") : r.phase === "go" ? t("react_tap") : t("react_wait");
  $("#r-time").textContent = r.time;
  const msg = $("#r-msg");
  msg.textContent = r.msg || t("react_intro");
  msg.className = "msg " + r.cls;
  const best = S.me.best_reaction ? t("react_best", { n: S.me.best_reaction }) : "";
  $("#r-meta").textContent = [best, t("react_runs", { n: S.me.plays_left })].filter(Boolean).join(". ");
  const sh = $("#r-share");
  if (sh) sh.hidden = !S.me.best_reaction;
}

function reactClear() {
  (S.react.timers || []).forEach(clearTimeout);
  S.react.timers = [];
}

async function reactPress() {
  const r = S.react;
  if (r.phase === "idle") {
    reactUi({ phase: "lights", msg: "", cls: "", time: "" });
    const seq = (r.seq = (r.seq || 0) + 1);
    let info;
    try { info = await api("/api/reaction/start", { method: "POST", body: {} }); }
    catch (e) { reactUi({ phase: "idle" }); return toast(errorMessage(e), "bad"); }
    if (r.phase !== "lights" || r.seq !== seq) return;  // игрок нажал до ответа сервера: фальстарт
    S.me.plays_left = info.plays_left;
    r.token = info.token;
    setGantry(0);
    for (let i = 1; i <= 5; i++) r.timers.push(setTimeout(() => setGantry(i), (info.lights_ms / 5) * i));
    r.timers.push(setTimeout(() => reactUi({ phase: "hold" }), info.lights_ms));
    r.timers.push(setTimeout(() => {
      setGantry(0);
      r.t0 = performance.now();
      reactUi({ phase: "go" });
    }, info.lights_ms + info.delay_ms));
  } else if (r.phase === "lights" || r.phase === "hold") {
    reactClear();
    setGantry(0);
    reactUi({ phase: "idle", msg: t("react_false"), cls: "bad", time: "" });
    haptic("bad");
  } else if (r.phase === "go") {
    const ms = Math.round(performance.now() - r.t0);
    reactUi({ phase: "idle", time: ms + " ms", msg: "", cls: "" });
    try {
      const res = await api("/api/reaction/finish", { method: "POST", body: { token: r.token, reaction_ms: ms } });
      S.me.coins = res.coins;
      S.me.best_reaction = res.best;
      S.me.plays_left = res.plays_left;
      const w = $(".wallet .big");
      if (w) w.textContent = fmt(res.coins);
      reactUi({ msg: res.rewarded ? t("react_reward", { n: res.reward }) : t("react_no_reward"), cls: res.rewarded ? "good" : "" });
    } catch (e) {
      reactUi({ msg: e.code === "invalid_time" || e.code === "bad_token" ? t("react_invalid") : errorMessage(e), cls: "bad" });
    }
  }
}

/* --- рейтинги --- */
async function topHtml() {
  const scopeSeg = seg("scope", ["global", "friends", "leagues"].map((k) => [k, t("scope_" + k)]), S.scope);
  if (S.scope === "leagues") return leaguesHtml(scopeSeg);
  const data = await api(`/api/leaderboard?scope=${S.scope}&board=${S.board}`);
  const boardSeg = seg("board", ["coins", "reaction", "quiz"].map((k) => [k, t("board_" + k)]), S.board);
  const value = (v) => (S.board === "coins" || S.board === "quiz" ? fmt(v) : v + " ms");
  const rows = data.rows.length
    ? `<div class="list">${data.rows.map((r) => `<div class="row${r.me ? " me" : ""}">
        <span class="pos">${r.rank}</span><span class="who"><b>${esc(r.name)}</b></span><span class="val">${esc(value(r.value))}</span></div>`).join("")}</div>`
    : emptyBox(t("no_rank"));
  const rank = data.me_rank && !data.rows.some((r) => r.me) ? `<p class="t-cap" style="margin-top:8px">${esc(t("your_rank", { n: data.me_rank }))}</p>` : "";
  const invite = S.me.invite_link
    ? `<section style="margin-top:24px"><h2 class="t-section">${esc(t("invite"))}</h2><p class="t-cap" style="margin:4px 0 12px">${esc(t("invite_sub", { n: 100 }))}</p>
       <button class="btn secondary" data-act="invite">${esc(t("invite"))}</button></section>` : "";
  return `<div style="display:flex;flex-direction:column;gap:8px;margin-bottom:12px">${scopeSeg}${boardSeg}</div>` + rows + rank + invite;
}

ACTIONS["play-tab"] = (el) => { if (S.react) reactClear(); S.react = null; S.playTab = el.dataset.v; haptic("select"); render(); };
ACTIONS.market = (el) => { S.market = el.dataset.v; render(); };
ACTIONS.scope = (el) => { S.scope = el.dataset.v; render(); };
ACTIONS.board = (el) => { S.board = el.dataset.v; render(); };
ACTIONS.pick = (el) => {
  const sel = findSelection(el.dataset.kind, el.dataset.id, el.dataset.ref || "");
  if (!sel) return;
  S.stake = Object.assign(sel, { amount: Math.min(100, S.me.limits.max_bet, Math.max(S.me.coins, 0)) });
  if (S.stake.amount < S.me.limits.min_bet) S.stake.amount = S.me.limits.min_bet;
  openSheet(stakeSheet());
};
ACTIONS["stake-chip"] = (el) => { const i = $("#stake-input"); if (i) i.value = el.dataset.v; updateStakePreview(); };
ACTIONS["place-bet"] = () => placeBet();
ACTIONS.react = () => reactPress();
ACTIONS["close-sheet"] = () => closeSheet();
