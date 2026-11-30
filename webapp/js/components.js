"use strict";
/* Переиспользуемые HTML-компоненты. */

const badge = (kind, text) => `<span class="badge ${kind || ""}">${esc(text)}</span>`;

function secHead(title, act, label, attrs) {
  const link = act ? `<button class="link-btn" data-act="${act}" ${attrs || ""}>${esc(label)}${icon("right")}</button>` : "";
  return `<div class="sec-head"><h2 class="t-section">${esc(title)}</h2>${link}</div>`;
}

function skeletonRows(n) {
  return '<div class="list">' + '<div class="sk-row"><i class="sk"></i><i class="sk"></i><i class="sk"></i></div>'.repeat(n || 6) + "</div>";
}
const skeleton = (withBlock) => (withBlock ? '<div class="sk sk-block"></div>' : "") + skeletonRows(6);

function stateBox(iconName, title, text, btn) {
  return `<div class="state">${icon(iconName)}${title ? `<h2 class="t-section">${esc(title)}</h2>` : ""}${text ? `<p>${esc(text)}</p>` : ""}${btn || ""}</div>`;
}
const retryBtn = () => `<button class="btn secondary" data-act="retry">${icon("refresh")}${esc(t("retry"))}</button>`;
function errorBox(e) {
  if (e && e.code === "network") return stateBox("wifioff", t("offline"), errorMessage(e), retryBtn());
  return stateBox("alert", "", errorMessage(e), retryBtn());
}
const emptyBox = (text, iconName) => stateBox(iconName || "inbox", "", text);

function avatarHtml(d, cls) {
  const url = S.photos[d.code];
  const label = d.number || d.code || "";
  const img = url && /^https?:\/\//.test(url)
    ? `<img src="${esc(url)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">` : "";
  return `<span class="avatar${cls ? " " + cls : ""}" ${teamVar(d.team_id, d.color)}><span class="no-img">${esc(label)}</span>${img}</span>`;
}

function driverRow(r, opts) {
  const o = opts || {};
  const sub = o.sub === undefined ? r.team : o.sub;
  return `<button class="row" data-act="driver" data-id="${esc(r.id)}" ${teamVar(r.team_id)}>
    <span class="pos">${val(r.pos)}</span><span class="tc"></span><span class="no">${esc(r.number || "")}</span>
    <span class="who"><b>${esc(r.name)}</b><span>${esc(sub)}</span></span>
    <span class="val">${esc(fmt(r.points))}</span>${icon("right", "chev")}</button>`;
}

function teamRow(r, driversByTeam) {
  const codes = (driversByTeam && driversByTeam[r.id] || []).join(" · ");
  return `<button class="row" data-act="team" data-id="${esc(r.id)}" ${teamVar(r.id)}>
    <span class="pos">${val(r.pos)}</span><span class="tc"></span>
    <span class="who"><b>${esc(r.name)}</b>${codes ? `<span>${esc(codes)}</span>` : ""}</span>
    <span class="val">${esc(fmt(r.points))}</span>${icon("right", "chev")}</button>`;
}

function seg(act, options, current) {
  return `<div class="seg" role="group">${options.map(([v, label]) =>
    `<button data-act="${act}" data-v="${esc(v)}" aria-pressed="${current === v}">${esc(label)}</button>`).join("")}</div>`;
}

function statGrid(items) {
  return `<div class="stats">${items.map(([v, label]) => `<div class="stat"><b>${esc(v)}</b><span>${esc(label)}</span></div>`).join("")}</div>`;
}

function countdownBlock(iso) {
  return `<div class="cd" data-cd="${esc(iso)}" role="timer">--:--:--</div>`;
}

/* ---------- верхняя панель, навигация, офлайн ---------- */
const TABS = ["home", "live", "cal", "results", "drivers"];

function renderTopbar() {
  const bar = $("#topbar");
  if (S.stack.length) {
    bar.innerHTML = `<button class="back" data-act="back" aria-label="${esc(t("back"))}">${icon("left")}<span class="t-section nowrap" id="page-title">${esc(S.title)}</span></button>`;
  } else {
    bar.innerHTML = `<div class="brand"><b>F1</b> RACE HUB</div>
      <div class="topbar-actions">
        <button class="icon-btn" data-act="open" data-page="notifications" aria-label="${esc(t("notifications"))}">${icon("bell")}</button>
        <button class="icon-btn" data-act="open" data-page="profile" aria-label="${esc(t("profile"))}">${icon("user")}</button>
      </div>`;
  }
}
function setTitle(text) {
  S.title = text;
  const el = $("#page-title");
  if (el) el.textContent = text;
}

function renderTabbar() {
  $("#tabbar").innerHTML = '<div class="inner">' + TABS.map((k) => `
    <button class="tab" data-act="tab" data-tab="${k}" ${S.tab === k ? 'aria-current="page"' : ""}>
      ${icon(k === "cal" ? "cal" : k)}<span>${esc(t("tab_" + k))}</span>
    </button>`).join("") + "</div>";
}

function renderBanner() {
  $("#banner").innerHTML = S.online ? "" :
    `<div class="offline" role="status">${icon("wifioff")}<span>${esc(t("offline"))}</span></div>`;
}

/* ---------- шторка ---------- */
function openSheet(html) {
  $("#sheet-body").innerHTML = html;
  $("#sheet").hidden = false;
  if (tg && tg.BackButton) tg.BackButton.show();
}
function closeSheet() {
  if ($("#sheet").hidden) return;
  $("#sheet").hidden = true;
  $("#sheet-body").innerHTML = "";
  S.stake = null;
  if (tg && tg.BackButton && !S.stack.length) tg.BackButton.hide();
}

function toast(msg, kind) {
  const el = $("#toast");
  el.textContent = msg;
  el.className = "toast" + (kind ? " " + kind : "");
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { el.hidden = true; }, 2600);
  if (kind) haptic(kind);
}

/* фото, которые не загрузились, просто скрываются: остаётся номер */
document.addEventListener("error", (ev) => {
  const el = ev.target;
  if (el && el.tagName === "IMG" && el.closest(".avatar")) el.remove();
}, true);
