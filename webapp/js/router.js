"use strict";
/* Маршрутизация: пять вкладок + стек подстраниц (с кнопкой «назад» Telegram). */
const PAGES = {};
const ACTIONS = {};
let lastPageKey = "";

const current = () => (S.stack.length ? S.stack[S.stack.length - 1] : { name: S.tab, params: {} });

function setView(html, rid) {
  if (rid !== undefined && rid !== S.renderId) return false;
  const view = $("#view");
  view.innerHTML = html;
  const cur = current();
  const key = cur.name + ":" + JSON.stringify(cur.params);
  if (key !== lastPageKey) {
    lastPageKey = key;
    view.classList.remove("page-in");
    void view.offsetWidth;
    view.classList.add("page-in");
  }
  return true;
}

function syncChrome() {
  renderTopbar();
  renderTabbar();
  if (tg && tg.BackButton) { if (S.stack.length) tg.BackButton.show(); else tg.BackButton.hide(); }
}

function stopTimers() {
  for (const k in S.timers) {
    if (S.timers[k]) { clearInterval(S.timers[k]); S.timers[k] = null; }
  }
}

function render() {
  const rid = ++S.renderId;
  stopTimers();
  const cur = current();
  if (S.react && !(cur.name === "games" && S.playTab === "start")) { reactClear(); S.react = null; }
  const fn = PAGES[cur.name];
  setView(skeleton(cur.name === "home"), rid);
  if (!fn) return Promise.resolve();
  return fn(rid, cur.params || {}).catch((e) => setView(errorBox(e), rid));
}

function goTab(tab) {
  if (S.tab === tab && !S.stack.length) { window.scrollTo(0, 0); return; }
  haptic("select");
  closeSheet();
  S.tab = tab;
  S.stack = [];
  syncChrome();
  render();
  window.scrollTo(0, 0);
}

function push(name, params) {
  closeSheet();
  current().scroll = window.scrollY;
  S.stack.push({ name, params: params || {} });
  S.title = "";
  syncChrome();
  render();
  window.scrollTo(0, 0);
}

function back() {
  if (!$("#sheet").hidden) return closeSheet();
  if (!S.stack.length) return;
  S.stack.pop();
  syncChrome();
  const y = current().scroll || 0;
  render().then(() => window.scrollTo(0, y));
}
if (tg && tg.BackButton) tg.BackButton.onClick(back);
