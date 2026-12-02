"use strict";
/* Ядро: Telegram SDK, состояние, сеть, форматирование. */
const tg = window.Telegram && window.Telegram.WebApp;

const S = {
  me: null, lang: "en", tab: "home", stack: [],
  cache: new Map(), renderId: 0, online: navigator.onLine !== false,
  photos: {}, calendar: null,
  gridTab: "drivers", playTab: "bets", market: "winner", scope: "global", board: "coins",
  res: { season: null, round: null, kind: "race" },
  drivers: new Map(), teams: new Map(), markets: null, stake: null, react: null,
  timers: { live: null }, live: { rows: null, last: null }, lastFire: 0, title: "",
};

const t = (key, vars) => {
  let s = (I18N[S.lang] && I18N[S.lang][key]) || I18N.en[key] || key;
  if (vars) for (const k in vars) s = s.replace("{" + k + "}", () => vars[k]);
  return s;
};
const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = (sel, root) => (root || document).querySelector(sel);
const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
const LOCALES = { ru: "ru-RU", uz: "uz-UZ", en: "en-GB" };
const locale = () => LOCALES[S.lang] || "en-GB";
const fmt = (n) => Number(n).toLocaleString({ ru: "ru-RU", uz: "uz-UZ" }[S.lang] || "en-US");
const userTz = () => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { return ""; } };
const dash = "–";
const val = (v) => (v === null || v === undefined || v === "" ? dash : v);

/* ---------- Telegram ---------- */
function haptic(kind) {
  const h = tg && tg.HapticFeedback;
  if (!h) return;
  try {
    if (kind === "good") h.notificationOccurred("success");
    else if (kind === "bad") h.notificationOccurred("error");
    else if (kind === "select") h.selectionChanged();
    else h.impactOccurred("light");
  } catch (e) { /* старые клиенты */ }
}

let lastViewport = "";
function applyViewport() {
  const h = tg && (tg.viewportStableHeight || tg.viewportHeight);
  let sa = {}, ca = {};
  try {
    sa = (tg && tg.safeAreaInset) || {};
    ca = (tg && tg.contentSafeAreaInset) || {};
  } catch (e) { /* нет API безопасных областей */ }
  // На компьютере событие приходит десятки раз с теми же значениями: лишние записи стилей дают мерцание
  const key = [h, sa.top, sa.bottom, ca.top].join("|");
  if (key === lastViewport) return;
  lastViewport = key;
  const root = document.documentElement.style;
  root.setProperty("--tg-vh", h ? h + "px" : "100vh");
  root.setProperty("--tg-safe-top", (sa.top || 0) + "px");
  root.setProperty("--tg-safe-bottom", (sa.bottom || 0) + "px");
  root.setProperty("--tg-content-top", (ca.top || 0) + "px");
}
let viewportFrame = 0;
const applyViewportSoon = () => {  // не чаще раза за кадр
  if (!viewportFrame) viewportFrame = requestAnimationFrame(() => { viewportFrame = 0; applyViewport(); });
};

function applyTheme() {
  // Основная тема тёмная; светлая готова в variables.css: достаточно data-theme="light".
  document.documentElement.dataset.theme = "dark";
  const css = getComputedStyle(document.documentElement);
  const bg = css.getPropertyValue("--bg").trim();
  const surface = css.getPropertyValue("--surface").trim();
  if (bg + surface === lastTheme) return;  // цвета шапки Telegram меняем только если они правда изменились
  lastTheme = bg + surface;
  try {
    if (tg && tg.setHeaderColor) tg.setHeaderColor(bg);
    if (tg && tg.setBackgroundColor) tg.setBackgroundColor(bg);
    if (tg && tg.setBottomBarColor) tg.setBottomBarColor(surface);
  } catch (e) { /* старые клиенты */ }
}
let lastTheme = "";

if (tg) {
  tg.ready();
  tg.expand();
  try { if (tg.disableVerticalSwipes) tg.disableVerticalSwipes(); } catch (e) { /* старые клиенты */ }
  if (tg.onEvent) {
    ["viewportChanged", "safeAreaChanged", "contentSafeAreaChanged"].forEach((ev) => tg.onEvent(ev, applyViewportSoon));
    tg.onEvent("themeChanged", applyTheme);
  }
}

/* ---------- команда: цвета ---------- */
const TEAM_COLORS = {
  red_bull: "#3671c6", ferrari: "#e8002d", mercedes: "#27f4d2", mclaren: "#ff8000",
  aston_martin: "#229971", alpine: "#0093cc", williams: "#64c4ff", rb: "#6692ff",
  haas: "#b6babd", sauber: "#52e252", audi: "#f50537", cadillac: "#a6a8aa",
};
function teamColor(id) {
  if (TEAM_COLORS[id]) return TEAM_COLORS[id];
  let h = 0;
  for (const ch of String(id || "x")) h = (h * 31 + ch.charCodeAt(0)) % 360;
  return `hsl(${h} 45% 55%)`;
}
const teamVar = (id, color) => `style="--team:${esc(color || teamColor(id))}"`;

/* ---------- сеть ---------- */
async function api(path, opts) {
  const o = opts || {};
  const headers = {};
  if (tg && tg.initData) headers.Authorization = "tma " + tg.initData;
  if (o.body !== undefined) headers["Content-Type"] = "application/json";
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), o.timeout || 15000);
  let res;
  try {
    res = await fetch(path, {
      method: o.method || "GET", headers, signal: ctl.signal,
      body: o.body !== undefined ? JSON.stringify(o.body) : undefined,
    });
  } catch (e) {
    const err = new Error("network");
    err.code = "network";
    throw err;
  } finally {
    clearTimeout(timer);
  }
  let data = {};
  try { data = await res.json(); } catch (e) { /* пустой ответ */ }
  if (!res.ok) {
    const err = new Error(data.error || "http_" + res.status);
    err.code = data.error || "http_" + res.status;
    throw err;
  }
  return data;
}
async function cached(path, ttl) {
  const hit = S.cache.get(path);
  if (hit && hit.exp > Date.now()) return hit.data;
  const data = await api(path);
  S.cache.set(path, { exp: Date.now() + (ttl || 45000), data });
  return data;
}

function errorMessage(e) {
  if (e && e.code === "unauthorized") return t("err_unauthorized");
  if (e && e.code === "upstream") return t("err_upstream");
  if (e && e.code === "network") return t("err_network");
  if (e && e.code === "rate_limited") return t("err_rate_limited");
  return t("loading_err");
}

/* ---------- время ---------- */
const SESSION_MIN = { fp1: 60, fp2: 60, fp3: 60, sprint_quali: 45, sprint: 45, quali: 60, race: 120 };
const sessionEnd = (s) => new Date(s.at).getTime() + (SESSION_MIN[s.key] || 60) * 60000;

/* Для узбекского названия дней и месяцев задаём сами: в части встроенных браузеров нет данных локали uz
   и вместо месяца выходит «M12». */
const UZ_MONTHS = ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek"];
const UZ_WEEKDAYS = ["Yak", "Dush", "Sesh", "Chor", "Pay", "Jum", "Shan"];
const uzHm = (d) => `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;

function fmtWhen(iso) {
  if (!iso) return dash;
  if (S.lang === "uz") {
    const d = new Date(iso);
    return `${UZ_WEEKDAYS[d.getDay()]}, ${d.getDate()} ${UZ_MONTHS[d.getMonth()]}, ${uzHm(d)}`;
  }
  return new Intl.DateTimeFormat(locale(), { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}
function fmtDay(iso) {
  if (S.lang === "uz") {
    const d = new Date(iso);
    return `${UZ_WEEKDAYS[d.getDay()]}, ${d.getDate()} ${UZ_MONTHS[d.getMonth()]}`;
  }
  return new Intl.DateTimeFormat(locale(), { weekday: "short", day: "numeric", month: "short" }).format(new Date(iso));
}
function fmtTime(iso) {
  return new Intl.DateTimeFormat(locale(), { hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}
function fmtDate(iso) {
  if (!iso) return "";
  if (S.lang === "uz") {
    const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
    return `${d.getDate()} ${UZ_MONTHS[d.getMonth()]}`;
  }
  return new Intl.DateTimeFormat(locale(), { day: "numeric", month: "short" }).format(new Date(iso.length === 10 ? iso + "T12:00:00" : iso));
}
function fmtRange(race) {
  const first = race.sessions.length ? race.sessions[0].at : null;
  const a = first ? fmtDate(first) : null, b = fmtDate(race.date);
  return a && a !== b ? `${a} – ${b}` : b;
}
const pad = (n) => String(n).padStart(2, "0");
function parts(ms) {
  const total = Math.max(0, Math.floor(ms / 1000));
  return { d: Math.floor(total / 86400), h: Math.floor(total / 3600) % 24, m: Math.floor(total / 60) % 60, s: total % 60 };
}
function clock(ms) {
  const p = parts(ms);
  const hh = p.d * 24 + p.h;
  return `${pad(hh)}:${pad(p.m)}:${pad(p.s)}`;
}
function countdownText(ms) {
  const p = parts(ms);
  return p.d > 0 ? `${p.d}${t("d")} ${pad(p.h)}:${pad(p.m)}:${pad(p.s)}` : `${pad(p.h)}:${pad(p.m)}:${pad(p.s)}`;
}
function lapTime(sec) {
  if (sec === null || sec === undefined || !isFinite(sec)) return dash;
  const m = Math.floor(sec / 60);
  const s = (sec - m * 60).toFixed(3).padStart(6, "0");
  return m ? `${m}:${s}` : (sec).toFixed(3);
}
function gapText(v) {
  if (v === null || v === undefined || v === "") return dash;
  if (typeof v === "number") return "+" + v.toFixed(3);
  return String(v);
}
function ago(iso) {
  if (!iso) return "";
  return Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
}

/* обратный отсчёт: обновляет все [data-cd] раз в секунду */
function tick() {
  const now = Date.now();
  $$("[data-cd]").forEach((el) => {
    const left = new Date(el.dataset.cd).getTime() - now;
    el.textContent = countdownText(left);
    if (left <= 0 && !el.dataset.fired && now - S.lastFire > 15000) {
      el.dataset.fired = "1";
      S.lastFire = now;
      setTimeout(() => { if ((["home", "cal"].includes(S.tab) && !S.stack.length) || current().name === "games") render(); }, 1200);
    }
  });
  $$("[data-clock]").forEach((el) => {
    const start = new Date(el.dataset.clock).getTime();
    el.textContent = clock(Math.max(0, now - start));
  });
}
setInterval(tick, 1000);
