"use strict";
/* Calendar: список этапов и страница этапа с расписанием в часовом поясе пользователя. */

function roundStatus(race) {
  if (race.done) return "completed";
  const now = Date.now();
  if (activeSession(race, now) || (race.start && now >= new Date(race.start).getTime())) return "live";
  return "upcoming";
}
function statusBadgeFor(st) {
  if (st === "live") return badge("live", t("st_live"));
  if (st === "completed") return badge("plain", t("st_completed"));
  return badge("", t("st_upcoming"));
}

PAGES.cal = async function (rid) {
  const cal = await cached("/api/calendar", 60000);
  S.calendar = cal;
  if (!cal.races.length) return void setView(emptyBox(t("season_over_sub"), "cal"), rid);
  const rows = cal.races.map((r) => {
    const st = roundStatus(r);
    const isNext = r.round === cal.next_round;
    return `<button class="row cal${st === "completed" ? " dim" : ""}" data-act="round" data-round="${r.round}" ${isNext ? "data-next" : ""}>
      <span class="rnd${isNext ? " next" : ""}">${r.round}</span>
      <span class="who"><b>${esc(r.name)}</b><span>${esc(r.place)}, ${esc(r.country)}</span></span>
      <span class="dates">${esc(fmtRange(r))}<br>${statusBadgeFor(st)}</span>${icon("right", "chev")}</button>`;
  }).join("");
  const sync = `<div class="tight"><button class="btn secondary" data-act="cal-sync" style="margin-bottom:12px">${icon("cal")}<span>${esc(t("cal_sync"))}</span></button></div>`;
  if (!setView(`${sync}<div class="list">${rows}</div>`, rid)) return;
  const next = $("[data-next]");
  if (next) next.scrollIntoView({ block: "center" });
};

PAGES.round = async function (rid, params) {
  const cal = S.calendar && S.calendar.races.length ? S.calendar : await cached("/api/calendar", 60000);
  S.calendar = cal;
  const race = cal.races.find((r) => r.round === params.round);
  if (!race) return void setView(emptyBox(t("no_data")), rid);
  setTitle(race.name);
  const st = roundStatus(race);
  const now = Date.now();
  const nextKey = (race.sessions.find((s) => new Date(s.at).getTime() > now) || {}).key;
  const hasSprint = race.sessions.some((s) => s.key === "sprint");
  const sessions = race.sessions.map((s) => {
    const over = sessionEnd(s) <= now;
    const running = !over && new Date(s.at).getTime() <= now;
    return `<div class="sess${over ? " done" : ""}${running ? " now" : ""}">
      <span class="name">${esc(t("s_" + s.key))}</span>
      ${running ? badge("live", t("st_live")) : s.key === nextKey && st !== "completed" ? badge("ok", t("next_session")) : ""}
      <span class="when">${esc(fmtTime(s.at))}<small>${esc(fmtDay(s.at))}</small></span></div>`;
  }).join("");
  const tz = userTz();
  const html = `<section class="tight"><div style="display:flex;justify-content:space-between;align-items:center;gap:12px">${statusBadgeFor(st)}
      <span class="t-cap">${esc(t("round", { n: race.round }))}${hasSprint ? " · " + esc(t("weekend_sprint")) : ""}</span></div>
    <h1 class="t-title" style="margin-top:12px">${esc(race.name)}</h1></section>
    <section>
      <div class="kv"><span>${esc(t("circuit"))}</span><b class="sport">${esc(race.circuit)}</b></div>
      <div class="kv"><span>${esc(t("location"))}</span><b class="sport">${esc(race.place)}, ${esc(race.country)}</b></div>
      <div class="kv"><span>${esc(t("dates"))}</span><b class="sport">${esc(fmtRange(race))}</b></div>
    </section>
    <section>${secHead(t("sessions"))}
      ${tz ? `<p class="t-cap" style="margin-top:4px">${esc(t("tz_note", { tz }))}</p>` : ""}
      <div class="list" style="margin-top:8px;border-top:0">${sessions || emptyBox(t("no_data"))}</div></section>
    ${st === "completed" ? `<button class="btn" data-act="results-round" data-season="${esc(race.season)}" data-round="${race.round}">${esc(t("open_results"))}</button>` : ""}
    ${st === "live" ? `<button class="btn" data-act="tab" data-tab="live">${esc(t("live_timing"))}</button>` : ""}`;
  if (!setView(html, rid)) return;
  loadRoundExtras(race, rid, st === "completed");
};

ACTIONS.round = (el) => push("round", { round: Number(el.dataset.round) });
ACTIONS["results-round"] = (el) => {
  S.res = { season: el.dataset.season, round: Number(el.dataset.round), kind: "race" };
  goTab("results");
};
