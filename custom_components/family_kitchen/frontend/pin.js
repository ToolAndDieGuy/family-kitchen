/* Pinning a recipe on this phone, and keeping its screen on.
 *
 * A phone that was locked for a while starts Home Assistant over, on its first page. While a recipe is pinned, that start goes back to it.
 * The pin is kept in this browser only, so one phone's recipe never turns up on another, or on the wall.
 */

const KEY = "family_kitchen_pin", KITCHEN = "/family_kitchen";
const HOUR = 3600e3, LASTS = 12 * HOUR, UNTOUCHED = 2 * HOUR;

/* The screen. Browsers only offer a wake lock on https. Over plain http, a silent video that plays does the same on phones. */
class Screen {
  constructor() {
    this.reasons = new Set();
    this.state = "off"; // or "on", "touch" when the browser waits for a tap, or "no"
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") this._on(); });
    // Left alone for two hours, the phone may sleep. The next touch starts over.
    window.addEventListener("pointerup", () => { if (!this.reasons.size) return; this._count(); if (this.state !== "on") this._on(); }, true);
  }
  hold(why) { this.reasons.add(why); this._count(); return this._on(); }
  release(why) { if (this.reasons.delete(why) && !this.reasons.size) { clearTimeout(this._timer); this._off(); } }
  _count() { clearTimeout(this._timer); this._timer = setTimeout(() => this._off(), UNTOUCHED); }
  _on() { return (this._busy ||= this._ask().finally(() => { this._busy = null; })); }
  async _ask() {
    if (!this.reasons.size || document.visibilityState !== "visible") return this.state;
    if (this.lock && !this.lock.released) return this.state;
    this.state = await this._lock() || await this._play();
    if (!this.reasons.size) this._off();
    return this.state;
  }
  async _lock() {
    try {
      const lock = this.lock = await navigator.wakeLock.request("screen");
      lock.addEventListener("release", () => { if (this.lock === lock) { this.lock = null; this.state = "off"; } });
      return "on";
    } catch { return null; /* plain http, or the browser won't */ }
  }
  async _play() {
    // Playing sound would stop the music. “Ambient” plays along with it, where the browser knows the word.
    try { if (navigator.audioSession) navigator.audioSession.type = "ambient"; } catch { /* it doesn't */ }
    if (!this.video) {
      const v = this.video = document.createElement("video");
      v.setAttribute("playsinline", ""); v.setAttribute("aria-hidden", "true"); v.tabIndex = -1; v.disableRemotePlayback = true;
      v.style.cssText = "position:fixed;left:0;bottom:0;width:2px;height:2px;opacity:.01;pointer-events:none";
      v.src = STILL;
      // An iPhone sleeps through a video that has no sound track, or is set to loop. So this one has a silent track, and starts over by hand.
      v.addEventListener("timeupdate", () => { if (v.currentTime > 15) v.currentTime = 0; });
      v.addEventListener("ended", () => { if (this.reasons.size) v.play().catch(() => {}); });
      v.addEventListener("pause", () => { if (this.video === v && !v.ended) this.state = "off"; });
    }
    if (!this.video.isConnected) document.body.append(this.video);
    try { await this.video.play(); return "on"; } catch (err) { return err?.name === "NotAllowedError" ? "touch" : "no"; }
  }
  _off() {
    const { lock, video } = this;
    this.lock = null; this.video = null; this.state = "off";
    lock?.release().catch(() => {});
    if (video) {
      video.pause(); video.remove();
      try { if (navigator.audioSession) navigator.audioSession.type = "auto"; } catch { /* nothing to put back */ }
    }
  }
}
const screenOn = new Screen();

/* The pin: { recipe, name, meal?, week?, cook?: { at, batches }, at, last }. */
const read = () => {
  try { const p = JSON.parse(localStorage.getItem(KEY)); return p?.recipe && Date.now() - p.at < LASTS ? p : null; } catch { return null; }
};
const write = (p) => {
  try { if (p) localStorage.setItem(KEY, JSON.stringify(p)); else localStorage.removeItem(KEY); return true; } catch { return false; }
};
const told = () => window.dispatchEvent(new CustomEvent("family-kitchen-pin"));
const pin = {
  get: read,
  is: (recipe, meal) => { const p = read(); return !!p && p.recipe === recipe && (p.meal || "") === (meal || ""); },
  /* Says whether it could be kept, and what the screen will do. */
  async set(p) {
    if (!write({ ...p, at: Date.now() })) return null;
    const state = await screenOn.hold("pin");
    told();
    return state;
  },
  change(more) { const p = read(); if (p) write({ ...p, ...more, at: Date.now() }); },
  clear() { write(null); screenOn.release("pin"); told(); },
  path: (p) => (p.meal ? `${KITCHEN}/dinners` : `${KITCHEN}/recipes/${p.recipe}`),
  /* True once after a start that went back to the pin, for the page that shows it. */
  due(fits) { const p = this.back && read(); if (!p || !fits(p)) return null; this.back = false; return p; },
};

/* A link to one view of a dashboard, like in a notification, opens what it says. A start on the first page, where this phone was left, or
 * a dashboard as a whole, like a button on the phone's home screen opens, goes to the pin.
 */
const FIRST = /^\/(?:(?:lovelace|home)(?:\/(?:0|default_view|overview))?)?\/?$/;
const house = () => document.querySelector("home-assistant")?.hass;
/* The first page can also be a dashboard of your own, chosen for this login or for the whole house. */
const chosen = () => { const hass = house(); return hass?.userData?.default_panel || hass?.systemData?.default_panel; };
const root = (path) => path.split("/")[1];
const board = (path) => house()?.panels?.[root(path)]?.component_name === "lovelace";
const first = (path) => {
  const own = chosen();
  return FIRST.test(path) || ((root(path) === own || board(path)) && /^\/[^/]+(?:\/0?)?$/.test(path));
};
/* The first page, or any view of a dashboard that can be it. */
const home = (path) => first(path) || [chosen(), "lovelace", "home"].includes(root(path));
const go = (path) => {
  pin.back = true;
  if (location.pathname === path) return;
  history.pushState(null, "", path);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
};
/* A dashboard that was already loading when the pin took over still opens its first view once it's ready, seconds later on a phone.
 * The phone app can also send the page to the first view by itself. For a while after opening, the pin goes first, until someone picks a page.
 */
let guard = null;
const keep = (starting) => {
  guard?.();
  let left = 3, touched = false;
  // Straight away, so Home Assistant never gets to draw the other page.
  const moved = (e) => {
    const p = read(), path = location.pathname, late = starting && !!e.detail?.replace && (home(path) || board(path));
    if (!p || path === pin.path(p)) return;
    if (late || (!touched && first(path))) { if (left-- > 0) go(pin.path(p)); else stop(); } else if (touched) stop();
  };
  const touch = () => { touched = true; };
  const stop = () => {
    clearTimeout(timer); guard = null;
    window.removeEventListener("location-changed", moved);
    for (const e of ["pointerdown", "keydown"]) window.removeEventListener(e, touch, true);
  };
  const timer = setTimeout(stop, 15000);
  guard = stop;
  window.addEventListener("location-changed", moved);
  for (const e of ["pointerdown", "keydown"]) window.addEventListener(e, touch, true);
};
const start = async () => {
  const last = read()?.last; // before this page is left, which writes it again
  if (!read()) return;
  screenOn.hold("pin");
  const came = new URL(performance.getEntriesByType("navigation")[0]?.name || location.href, location.href).pathname;
  for (let i = 0; i < 300; i++) {
    const hass = house();
    // Which page is first arrives a little after the rest. Older versions of Home Assistant never say.
    if (hass?.panels && hass.states && hass.user && ((hass.userData && hass.systemData) || i > 25)) {
      const p = read();
      if (!p || !hass.panels.family_kitchen || !(first(came) || came === last || came === pin.path(p))) return;
      keep(true);
      go(pin.path(p));
      return;
    }
    await new Promise((r) => setTimeout(r, 200));
  }
};
// An update loads this file a second time on a page that stays open. The first one keeps going.
if (!window.familyKitchenPin) {
  window.familyKitchenPin = { pin, screenOn };
  const leave = () => { const p = read(); if (p) write({ ...p, last: location.pathname }); };
  /* The Android app can go back to the first view each time it's put away or opened again, without loading the page anew.
   * Nobody picks a page while it's hidden, or without touching anything, so those moves are the app's. The phone's own back button isn't one.
   * Taken back straight away, like above.
   */
  let at = location.pathname, touched = 0;
  for (const e of ["pointerdown", "keydown"]) window.addEventListener(e, () => { touched = Date.now(); }, true);
  const sent = (e) => {
    const p = read(), from = at;
    at = location.pathname;
    if (!p || !home(at) || (at !== "/" && root(at) === root(from))) return;
    if (document.visibilityState === "hidden" || (e.type !== "popstate" && from === pin.path(p) && Date.now() - touched > 3000)) go(pin.path(p));
  };
  for (const e of ["location-changed", "popstate"]) window.addEventListener(e, sent);
  document.addEventListener("visibilitychange", () => {
    const p = read();
    if (document.visibilityState === "hidden") leave();
    else if (!p) { screenOn.release("pin"); told(); }
    else keep(false);
  });
  window.addEventListener("pagehide", leave);
  // Another tab of the same browser can unpin it.
  window.addEventListener("storage", (e) => { if (e.key === KEY) { if (read()) screenOn.hold("pin"); else screenOn.release("pin"); told(); } });
}

// 20 seconds of black, 64 by 64, with a silent sound track.
const STILL = "data:video/mp4;base64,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BAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAABMAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAAaHN0Y28AAAAAAAAAFgAADiwAABTeAAAU7AAAFSIAABVUAAAVigAAFc8AABYFAAAWNwAAFm0AABajAAAW2QAAFwsAABdBAAAXdwAAF60AABfjAAAYFQAAGEsAABiBAAAYtwAAGOkAAAAac2dwZAEAAAByb2xsAAAAAgAAAAH//wAAABxzYmdwAAAAAHJvbGwAAAABAAABsAAAAAEAAABhdWR0YQAAAFltZXRhAAAAAAAAACFoZGxyAAAAAAAAAABtZGlyYXBwbAAAAAAAAAAAAAAAACxpbHN0AAAAJKl0b28AAAAcZGF0YQAAAAEAAAAATGF2ZjYzLjEuMTAyAAAACGZyZWUAAArxbWRhdNwATGF2YzYzLjEuMTAyAAIwQA4BGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwAAAmIGBf//XtxF6b3m2Ui3lizYINkj7u94MjY0IC0gY29yZSAxNjUgLSBILjI2NC9NUEVHLTQgQVZDIGNvZGVjIC0gQ29weWxlZnQgMjAwMy0yMDI1IC0gaHR0cDovL3d3dy52aWRlb2xhbi5vcmcveDI2NC5odG1sIC0gb3B0aW9uczogY2FiYWM9MCByZWY9MyBkZWJsb2NrPTE6MDowIGFuYWx5c2U9MHgxOjB4MTExIG1lPWhleCBzdWJtZT03IHBzeT0xIHBzeV9yZD0xLjAwOjAuMDAgbWl4ZWRfcmVmPTEgbWVfcmFuZ2U9MTYgY2hyb21hX21lPTEgdHJlbGxpcz0xIDh4OGRjdD0wIGNxbT0wIGRlYWR6b25lPTIxLDExIGZhc3RfcHNraXA9MSBjaHJvbWFfcXBfb2Zmc2V0PS0yIHRocmVhZHM9MiBsb29rYWhlYWRfdGhyZWFkcz0xIHNsaWNlZF90aHJlYWRzPTAgbnI9MCBkZWNpbWF0ZT0xIGludGVybGFjZWQ9MCBibHVyYXlfY29tcGF0PTAgY29uc3RyYWluZWRfaW50cmE9MCBiZnJhbWVzPTAgd2VpZ2h0cD0wIGtleWludD0yNTAga2V5aW50X21pbj0yIHNjZW5lY3V0PTQwIGludHJhX3JlZnJlc2g9MCByY19sb29rYWhlYWQ9NDAgcmM9Y3JmIG1idHJlZT0xIGNyZj0yMy4wIHFjb21wPTAuNjAgcXBtaW49MCBxcG1heD02OSBxcHN0ZXA9NCBpcF9yYXRpbz0xLjQwIGFxPTE6MS4wMACAAAAAGmWIhAV///8PRQABQt8nJyddddddddddddeAAAAABkGaOAr4RgAAAAdBmlQCvhGAAAAABkGaYBXwjAAAAAZBmoAV8IwAAAAGQZqgFfCMAAAABkGawBXwjAAAAAZBmuAV8IwAAAAGQZsAFfCMAAAABkGbIBXwjAAAAAZBm0AV8IwAAAAGQZtgFfCMAAAABkGbgBXwjAAAAAZBm6AV8IwAAAAGQZvAFfCMAAAABkGb4BXwjAAAAAZBmgAV8IwAAAAGQZogFfCMAAAABkGaQBXwjAAAAAZBmmAV8IwBGCAHAAAABkGagBXwjAEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHAAAABkGaoBXwjAEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcAAAAGQZrAFfCMARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcAAAAGQZrgFfCMARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggB9wATGF2YzYzLjEuMTAyAAIwQA4BGCAHARggBwEYIAcAAAAGQZsAFfCMARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcAAAAGQZsgFfCMARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwAAAAZBm0AV8IwBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwAAAAZBm2AV8IwBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwAAAAZBm4AV8IwBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwAAAAZBm6AV8IwBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHAAAABkGbwBXwjAEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHAAAABkGb4BXwjAEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHAAAABkGaABXwjAEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHAAAABkGaIBXwjAEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHAAAABkGaQBXwjAEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcAAAAGQZpgFfCMARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcAAAAGQZqAFPCMARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcAAAAGQZqgFPCMARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcAAAAGQZrAFPCMARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwAAAAZBmuAS8IwBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBw==";

if (window.familyKitchenPin.pin === pin) start();
const shared = window.familyKitchenPin;
export { shared as pinned };
