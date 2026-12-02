"use strict";
/* Подписка на календарь сезона (.ics) для Google и Apple Календаря. */

const calUrl = () => `${location.origin}/calendar.ics?lang=${S.lang}`;

ACTIONS["cal-sync"] = () => {
  openSheet(`<h2 class="t-section" style="margin-bottom:8px">${esc(t("cal_sync"))}</h2>
    <p class="t-cap" style="margin-bottom:12px">${esc(t("cal_sync_hint"))}</p>
    <input id="cal-url" class="input mono" readonly value="${esc(calUrl())}" style="font-size:13px;margin-bottom:12px" onfocus="this.select()">
    <button class="btn" data-act="cal-open">${esc(t("cal_open"))}</button>
    <button class="btn secondary" data-act="cal-copy" style="margin-top:8px">${esc(t("cal_copy"))}</button>`);
};
ACTIONS["cal-open"] = () => {
  if (tg && tg.openLink) tg.openLink(calUrl()); else window.open(calUrl(), "_blank");
};
ACTIONS["cal-copy"] = async () => {
  try {
    await navigator.clipboard.writeText(calUrl());
  } catch (e) {
    const input = $("#cal-url");  // запасной способ для старых клиентов
    if (input) { input.select(); document.execCommand("copy"); }
  }
  toast(t("copied"), "good");
};
