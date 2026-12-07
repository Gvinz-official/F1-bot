"use strict";
/* Точка входа: делегирование событий и запуск. */

ACTIONS.tab = (el) => goTab(el.dataset.tab);
ACTIONS.retry = () => (S.me ? render() : boot());
ACTIONS.back = () => back();

document.addEventListener("click", async (ev) => {
  const el = ev.target.closest("[data-act]");
  if (!el || el.disabled || el.tagName === "SELECT" || el.tagName === "INPUT") return;
  const fn = ACTIONS[el.dataset.act];
  if (!fn) return;
  try {
    await fn(el, ev);
  } catch (e) {
    toast(errorMessage(e), "bad");
  }
});

document.addEventListener("input", (ev) => {
  if (ev.target.id === "stake-input") updateStakePreview();
});

document.addEventListener("change", async (ev) => {
  const el = ev.target;
  if (!el.dataset || !el.dataset.act) return;
  if (el.tagName === "SELECT") return ACTIONS[el.dataset.act] && ACTIONS[el.dataset.act](el);
  if (el.dataset.act === "notif-kind") {
    try {
      await api("/api/settings", { method: "POST", body: { notif: { [el.dataset.k]: el.checked } } });
      if (S.me && S.me.notif) S.me.notif[el.dataset.k] = el.checked;
      toast(t("saved"), "good");
    } catch (e) {
      el.checked = !el.checked;
      toast(errorMessage(e), "bad");
    }
    return;
  }
  if (el.dataset.act === "notify") {
    try {
      await api("/api/settings", { method: "POST", body: { notify: el.checked } });
      S.me.notify = el.checked;
      document.querySelectorAll('[data-act="notif-kind"]').forEach((box) => { box.disabled = !el.checked; });
      const hint = $("#notif-hint");
      if (hint) hint.hidden = el.checked;
      toast(t("saved"), "good");
    } catch (e) {
      el.checked = !el.checked;
      toast(errorMessage(e), "bad");
    }
  }
});

document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && !$("#sheet").hidden) closeSheet();
  if (ev.key === "Enter" && ev.target.matches && ev.target.matches('[role="button"][data-act]')) ev.target.click();
});

window.addEventListener("offline", () => { S.online = false; renderBanner(); });
window.addEventListener("online", () => {
  S.online = true;
  renderBanner();
  if ($('#view [data-act="retry"]')) ACTIONS.retry();
});

async function boot() {
  applyViewport();
  applyTheme();
  renderBanner();
  syncChrome();
  setView(skeleton(true));
  try {
    S.me = await api("/api/me");
    S.lang = S.me.lang;
    document.documentElement.lang = S.lang;
    const tz = userTz();
    if (tz && tz !== S.me.tz) api("/api/settings", { method: "POST", body: { tz } }).catch(() => {});
    // фото необязательны: если источник недоступен, остаются номера
    S.photosReady = cached("/api/photos", 6 * 3600 * 1000)
      .then((d) => { S.photos = d.photos || {}; }).catch(() => {});
    syncChrome();
    render();
  } catch (e) {
    setView(errorBox(e));
  }
}
boot();
