/* Family Kitchen's own app in the sidebar: dinners, groceries, recipes and ingredients.
 *
 * Dinners and groceries are the dashboard cards. Recipes and ingredients are
 * edited in place: every field saves when you leave it, and each change can be
 * taken back from the message that follows it.
 */
import { AISLES, DAYS, DinnersCard, EFFORTS, GroceriesCard, KitchenCard, LONG, TIERS, UNIT_NAMES, count, dollars, esc, link, num, pin, shortDate } from "./family-kitchen.js";

const BASE = "/family_kitchen";
const TABS = [["dinners", "Dinners"], ["groceries", "Groceries"], ["recipes", "Recipes"], ["ingredients", "Ingredients"]];
const MEALS = ["Dinner", "Breakfast", "Lunch", "Snack", "Drink"];
const PROTEINS = ["Beef", "Chicken", "Pork", "Venison", "Fish", "Dairy", "Vegetarian"];
const KEEPS = ["About a week", "A few weeks", "Months"];
const BATCHES = [["Whole recipe", "The whole recipe"], ["Scale to us", "Just enough for us"]];
const NUTRITION = [["calories", "Calories"], ["protein", "Protein, g"], ["carbs", "Carbs, g"], ["fat", "Fat, g"]];
const LABELS = { tier: "List", meal_types: "Meal", effort: "Effort", protein: "Main ingredient", servings: "Serves", total_time: "Time", cost: "Food costs", batch: "When shopping, buy", source: "From", source_link: "Link", pairs_with: "Goes well with", name: "Name", steps: "Steps", notes: "Notes", about: "Description", nutrition: "Per serving" };
const WAITING = { price: "No price", old: "Old price", brand: "Brand to choose" };
const HUES = { Favorites: 145, "To try": 45, Bulk: 215, Low: 145, Medium: 45, High: 5, Beef: 5, Chicken: 40, Pork: 335, Venison: 25, Fish: 200, Vegetarian: 125, Dairy: 260 };
const hue = (v) => HUES[v] ?? [...String(v)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
const blank = (r) => `<i style="background:hsl(${hue(r.protein && r.protein !== "None" ? r.protein : (r.meal_types || [])[0] || "")} 40% 50% / .18)"></i>`;
const pill = (v) => `<span class="pill" style="--h:${hue(v)}">${esc(v)}</span>`;
const natural = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
const minutes = (text) => {
  if (!text) return Infinity;
  const h = /([\d.]+)(?:\s*(?:½|1\/2))?\s*(?:h|hr|hour)/i.exec(text), m = /(\d+)\s*(?:m|min)/i.exec(text);
  return h || m ? (h ? Number(h[1]) * 60 : 0) + (m ? Number(m[1]) : 0) : Infinity;
};
const remember = (key, value) => {
  try { if (value === undefined) return JSON.parse(localStorage.getItem("family_kitchen_" + key)); localStorage.setItem("family_kitchen_" + key, JSON.stringify(value)); } catch { /* private window: starts fresh each time */ }
  return null;
};

const CSS = `
:host { display: flex; flex-direction: column; height: 100vh; height: 100dvh; padding: 0 env(safe-area-inset-right, 0px) 0 env(safe-area-inset-left, 0px); background: var(--primary-background-color); }
#page { display: contents; }
.bar { display: flex; align-items: center; gap: 4px; padding: 0 12px; padding-top: env(safe-area-inset-top, 0); min-height: 56px; border-bottom: 1px solid var(--line); background: var(--app-header-background-color, var(--primary-background-color)); color: var(--app-header-text-color, inherit); flex: none; }
.bar b { font-size: 20px; font-weight: 500; margin: 0 18px 0 6px; white-space: nowrap; }
#strip:not(:empty) { display: flex; align-items: center; gap: 8px; padding: 6px 12px; border-bottom: 1px solid var(--line); background: var(--secondary-background-color); flex: none; }
#strip span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } #strip b { font-weight: 500; }
.menu { width: 48px; height: 48px; display: none; place-items: center; }
.menu.show { display: grid; }
.menu svg { width: 24px; fill: currentColor; }
.tabs { display: flex; gap: 4px; align-self: stretch; }
.tabs a { display: flex; align-items: center; padding: 0 16px; color: inherit; text-decoration: none; font-weight: 500; border-bottom: 3px solid transparent; border-top: 3px solid transparent; opacity: .75; }
.tabs a[aria-current] { border-bottom-color: currentColor; opacity: 1; }
#view { flex: 1; min-height: 0; overflow: auto; overscroll-behavior: contain; position: relative; }
#view:focus { outline: none; }
.in { padding: 20px clamp(12px, 2vw, 28px) 96px; }

.tools { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 14px; }
.tools h1 { font-size: 26px; font-weight: 500; margin-right: 8px; }
.tools .find { flex: 1 1 240px; max-width: 420px; }
.tools .push { margin-left: auto; }
.seg { display: flex; border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
.seg button { min-height: 46px; padding: 0 16px; font-weight: 500; }
.seg button[aria-pressed=true] { background: var(--pick); color: var(--on-pick, #fff); }
.btn.small.on::after { content: none; }
.pill { display: inline-block; padding: 2px 9px; border-radius: 6px; font-size: 15px; line-height: 1.45; background: hsl(var(--h) 60% 50% / .2); white-space: nowrap; }
.pills { display: inline-flex; flex-wrap: wrap; gap: 5px; }
.none { color: var(--soft); opacity: .8; }
.flag { color: var(--warn); }

/* Tables */
.wide { overflow: visible; }
table { border-collapse: separate; border-spacing: 0; width: 100%; font-size: 16px; }
thead th { position: sticky; top: 0; z-index: 3; background: var(--primary-background-color); text-align: left; font-weight: 500; border-bottom: 2px solid var(--primary-text-color); padding: 0; white-space: nowrap; }
thead th button { min-height: 46px; padding: 0 10px; font-weight: 500; width: 100%; }
thead th[aria-sort=ascending] button::after { content: " ↑"; } thead th[aria-sort=descending] button::after { content: " ↓"; }
td { border-bottom: 1px solid var(--line); padding: 0; height: 52px; vertical-align: middle; }
tr.sel td { background: hsl(from var(--pick) h s l / .12); }
.cell { width: 100%; min-height: 52px; padding: 6px 10px; border-radius: 6px; }
@media (hover: hover) { .cell:hover, .ed:hover, .val:hover { background: var(--secondary-background-color); } }
.cell[aria-expanded=true], .val[aria-expanded=true] { box-shadow: inset 0 0 0 2px var(--pick); }
.namecell { display: flex; align-items: center; gap: 12px; min-width: 250px; color: inherit; text-decoration: none; padding: 5px 10px; min-height: 52px; font-weight: 500; }
@media (hover: hover) { .namecell:hover span { text-decoration: underline; text-underline-offset: 3px; } }
.namecell img, .namecell i { width: 42px; height: 42px; object-fit: cover; border-radius: 8px; flex: none; background: var(--secondary-background-color); }
.box { width: 48px; height: 52px; display: grid; place-items: center; cursor: pointer; }
.box input { width: 21px; height: 21px; accent-color: var(--pick); cursor: pointer; }
.act { position: fixed; left: 50%; transform: translateX(-50%); bottom: calc(18px + env(safe-area-inset-bottom, 0px)); z-index: 6; display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 8px; padding: 10px 12px; border-radius: 14px; background: var(--card-background-color); border: 1px solid var(--line); box-shadow: 0 6px 28px rgba(0,0,0,.35); max-width: 96vw; }
.act b { font-weight: 500; padding: 0 8px; }

/* Gallery and phone list */
.gallery { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 18px; }
.tile { display: block; color: inherit; text-decoration: none; border: 1px solid var(--line); border-radius: 12px; overflow: hidden; height: 100%; background: var(--card-background-color); }
.tile img, .tile i { display: block; width: 100%; aspect-ratio: 3 / 2; object-fit: cover; background: var(--secondary-background-color); }
.tile div { padding: 12px 14px 14px; }
.tile b { display: block; font-weight: 500; font-size: 17px; line-height: 1.25; margin-bottom: 8px; }
.row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 12px; align-items: center; padding: 11px 0; border-bottom: 1px solid var(--line); color: inherit; text-decoration: none; min-height: 64px; }
.row b { font-weight: 500; font-size: 17px; display: block; margin-bottom: 5px; line-height: 1.25; }
.row img { width: 64px; height: 64px; border-radius: 10px; object-fit: cover; }

/* A recipe */
.rec { display: grid; grid-template-columns: minmax(290px, 340px) minmax(0, 1fr); gap: 8px 44px; align-items: start; max-width: 1840px; }
.rec > .head { grid-column: 1 / -1; }
.crumbs { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 8px; }
.crumbs .push { margin-left: auto; }
.back { color: var(--pick); text-decoration: none; min-height: 44px; display: inline-flex; align-items: center; padding-right: 12px; }
.ed { display: block; width: 100%; font: inherit; color: inherit; background: transparent; border: 0; border-radius: 6px; padding: 6px 8px; margin: 0 -8px; width: calc(100% + 16px); resize: none; overflow: hidden; line-height: inherit; min-height: 38px; }
.ed:focus { outline: 2px solid var(--pick); outline-offset: 0; background: var(--card-background-color); }
.ed::placeholder { color: var(--soft); opacity: .8; }
.title { font-size: clamp(26px, 2.6vw, 38px); font-weight: 500; line-height: 1.15; }
.lede { max-width: 80ch; }
.cover { width: 100%; aspect-ratio: 4 / 3; object-fit: cover; border-radius: 12px; display: block; margin-bottom: 8px; }
.props { display: grid; grid-template-columns: 1fr; }
.prop { display: grid; grid-template-columns: 116px minmax(0, 1fr); align-items: start; gap: 4px; border-bottom: 1px solid var(--line); padding: 3px 0; }
.prop > label, .prop > span.lab { color: var(--soft); font-size: 15px; padding: 9px 0; line-height: 1.3; }
.val { min-height: 42px; width: 100%; padding: 6px 8px; border-radius: 6px; }
.prop .ed { margin: 0; width: 100%; padding: 9px 8px; }
details.rest summary { display: none; }
.nums { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 10px; padding: 6px 0; }
.nums label { color: var(--soft); font-size: 14px; } .nums .ed { min-height: 40px; }
.body { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px 48px; min-width: 0; }
@media (min-width: 1500px) { .body { grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); } .body .full { grid-column: 1 / -1; } }
.body h2, .rec h2 { font-size: 20px; font-weight: 500; margin: 20px 0 6px; }
.lines li { display: grid; grid-template-columns: minmax(0, 1fr) auto 40px; gap: 2px 14px; align-items: center; border-bottom: 1px solid var(--line); padding: 3px 0; }
.lines li.text { grid-template-columns: 30px minmax(0, 1fr) 40px; align-items: start; }
.lines li.text .n { padding-top: 9px; font-weight: 500; color: var(--pick); font-size: 18px; }
.lines li.text .ed { font-size: 18px; line-height: 1.5; }
.lines li.notes { grid-template-columns: minmax(0, 1fr) 40px; }
.lines li.headline .ed { font-weight: 500; font-size: 18px; }
.lines .ed { margin: 0 0 0 -8px; width: calc(100% + 8px); }
.dots { width: 40px; height: 44px; display: grid; place-items: center; font-size: 22px; line-height: 1; color: var(--soft); border-radius: 6px; }
.buys { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; max-width: 280px; }
.chip { border: 1px solid var(--line); border-radius: 8px; padding: 5px 10px; min-height: 36px; font-size: 15px; line-height: 1.3; }
.chip.warn { border-color: var(--warn); }
.chip.off { border-color: transparent; color: var(--soft); }
.lines li .ask { grid-column: 1 / -1; font-size: 15px; padding: 0 0 8px; color: var(--warn); }
.more { display: flex; flex-wrap: wrap; gap: 4px 18px; }

/* The little window for one field */
#pop { position: fixed; z-index: 12; width: 300px; max-width: 96vw; max-height: min(440px, 70vh); overflow: auto; background: var(--card-background-color); border: 1px solid var(--line); border-radius: 12px; box-shadow: 0 10px 40px rgba(0,0,0,.4); padding: 10px; }
#pop[hidden] { display: none; }
#pop h3 { font-size: 15px; font-weight: 500; color: var(--soft); padding: 2px 6px 8px; }
#pop .o { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 46px; padding: 4px 8px; border-radius: 8px; }
#pop .o:hover, #pop .o:focus-visible { background: var(--secondary-background-color); }
#pop .o[aria-pressed=true]::after { content: "✓"; margin-left: auto; font-size: 18px; }
#pop .field { width: 100%; margin-bottom: 6px; }
#pop p { padding: 4px 8px 8px; font-size: 15px; }
#pop .acts { margin-top: 6px; }
.shade { display: none; }
.ingt { min-width: 1120px; }
.scrollx { overflow-x: auto; }
.gear { margin-left: auto; width: 48px; height: 48px; display: grid; place-items: center; border-radius: 8px; } .gear svg { width: 24px; height: 24px; fill: var(--soft); }
.old { color: var(--warn); }
.slim { display: none; }

@media (max-width: 1000px) { .rec { grid-template-columns: minmax(0, 1fr); } .rec > aside { order: 2; } .rec > .body { order: 3; } .cover { max-width: 560px; } }
@media (max-width: 760px) {
  .bar b, .gear { display: none; } .slim { display: inline-block; }
  .tabs { flex: 1; overflow-x: auto; scrollbar-width: none; } .tabs a { padding: 0 8px; font-size: 15px; } .bar { padding-left: 4px; padding-right: 4px; gap: 0; }
  .in { padding: 14px 14px 110px; } details.rest summary { display: flex; }
  .ingt td:first-child, .ingt th:first-child { position: sticky; left: -14px; background: var(--primary-background-color); z-index: 2; max-width: 170px; } .ingt th:first-child { z-index: 4; }
  .tools h1 { flex-basis: 100%; } .tools .push { margin-left: 0; }
  .lines li { grid-template-columns: minmax(0, 1fr) 40px; } .lines li .buys { grid-column: 1; grid-row: 2; justify-content: flex-start; padding-bottom: 6px; max-width: none; } .lines li .dots { grid-column: 2; grid-row: 1; }
  .lines li.text { grid-template-columns: 26px minmax(0, 1fr) 40px; } .lines li.text .dots { grid-column: 3; } .lines li.notes .dots { grid-column: 2; }
  #pop { left: 0 !important; right: 0; top: auto !important; bottom: 0; width: 100%; max-width: 100%; border-radius: 16px 16px 0 0; max-height: 75vh; padding: 14px 14px calc(14px + env(safe-area-inset-bottom, 0px)); }
  .shade.show { display: block; position: fixed; inset: 0; background: rgba(0,0,0,.45); z-index: 11; }
}
`;

/* Inside the app, a recipe opens as a page. From the week it opens on top, to look at while planning. */
const go = (path, replace = false) => {
  history[replace ? "replaceState" : "pushState"](null, "", path);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace } }));
};
// A screen that stays open through an update loads this file a second time. It keeps what it has until it's refreshed.
const define = (tag, cls) => { if (!customElements.get(tag)) customElements.define(tag, cls); };
const inApp = (Card) => class extends Card { do_recipe({ id }) { this.dialog.close(); go(`${BASE}/recipes/${id}`); } };
define("family-kitchen-app-dinners", class extends DinnersCard {});
define("family-kitchen-app-groceries", inApp(GroceriesCard));

class FamilyKitchenPanel extends KitchenCard {
  constructor() {
    super();
    this.shadowRoot.querySelector("style").insertAdjacentHTML("afterend", `<style>${CSS}</style>`);
    this.page.className = "";
    this.toaster.insertAdjacentHTML("beforebegin", `<div class="shade"></div><div id="pop" role="dialog" hidden></div>`);
    this.popper = this.shadowRoot.getElementById("pop");
    this.shade = this.shadowRoot.querySelector(".shade");
    this.find = ""; this.finding = ""; this.sel = new Set();
    this.filter = { tier: [], meal_types: [], effort: [], protein: [], look: false };
    this.aisle = []; this.waiting = null;
    this.look = remember("view") || "table";
    this.sort = remember("sort") || ["name", 1];
    this.isort = ["name", 1];
    this.shadowRoot.addEventListener("focusout", (e) => { if (!this._painting && e.target.matches?.(".ed")) this._leave(e.target); });
    this.shadowRoot.addEventListener("toggle", (e) => { if (e.target.matches?.(".rest") && !this._painting) this._rest = e.target.open; }, true);
    this.shadowRoot.addEventListener("keydown", (e) => this._key(e));
    this._later = new Map();
    this.shadowRoot.addEventListener("pointerdown", () => { this._down = true; });
    this._up = () => { if (this._down) setTimeout(() => { this._down = false; const late = [...this._later]; this._later.clear(); for (const [el, html] of late) if (el.isConnected) this._paint(el, html); if (this.pop) this._place(); }, 30); };
    this._resize = () => { this._place(); if (this._narrow !== this._small()) { this._narrow = this._small(); this._draw(); } };
  }
  connectedCallback() { super.connectedCallback(); window.addEventListener("resize", this._resize); for (const e of ["pointerup", "pointercancel"]) window.addEventListener(e, this._up, true); }
  disconnectedCallback() { super.disconnectedCallback(); window.removeEventListener("resize", this._resize); for (const e of ["pointerup", "pointercancel"]) window.removeEventListener(e, this._up, true); }
  set hass(hass) { super.hass = hass; this._pass(); }
  get hass() { return this._hass; }
  set narrow(value) { this._slim = value; this._menu(); }
  set panel(value) { this._panel = value; }
  set route(route) {
    const [tab, id] = (route?.path || "").split("/").filter(Boolean);
    const was = `${this.tab}/${this.rid}`;
    this.tab = TABS.some(([key]) => key === tab) ? tab : "dinners";
    this.rid = this.tab === "recipes" ? id || null : null;
    if (was === `${this.tab}/${this.rid}`) return;
    this._shut(); this.draft = null; this.r = null; this.sel.clear();
    if (this.feed) this._draw(true);
  }
  _small() { return innerWidth <= 760; }

  /* The frame: a bar with the tabs, and one view under it. */
  draw() {
    let moved = this._moved;
    this._moved = false;
    const v = this.shadowRoot.getElementById("view");
    if (!v) {
      this._narrow = this._small();
      this.page.innerHTML = `<div class="bar"><button class="menu" data-do="sidebar" aria-label="Open the Home Assistant menu"><svg viewBox="0 0 24 24"><path d="M3 6h18v2H3V6m0 5h18v2H3v-2m0 5h18v2H3v-2Z"/></svg></button><b>Family Kitchen</b><nav class="tabs"></nav><button class="gear" data-do="settings" aria-label="Kitchen settings"><svg viewBox="0 0 24 24"><path d="M12 15.5A3.5 3.5 0 1 1 12 8.5a3.5 3.5 0 0 1 0 7m7.43-2.53c.04-.32.07-.64.07-.97s-.03-.66-.07-1l2.11-1.63c.19-.15.24-.42.12-.64l-2-3.46c-.12-.22-.39-.31-.61-.22l-2.49 1a7.3 7.3 0 0 0-1.69-.98l-.37-2.65A.5.5 0 0 0 14 2h-4a.5.5 0 0 0-.5.42l-.37 2.65c-.63.25-1.17.59-1.69.98l-2.49-1c-.22-.09-.49 0-.61.22l-2 3.46a.49.49 0 0 0 .12.64L4.57 11c-.04.34-.07.67-.07 1s.03.65.07.97l-2.11 1.66a.49.49 0 0 0-.12.64l2 3.46c.12.22.39.3.61.22l2.49-1.01c.52.4 1.06.74 1.69.99l.37 2.65c.04.24.25.42.5.42h4c.25 0 .46-.18.5-.42l.37-2.65c.63-.26 1.17-.59 1.69-.99l2.49 1.01c.22.08.49 0 .61-.22l2-3.46a.49.49 0 0 0-.12-.64z"/></svg></button></div><div id="strip"></div><main id="view" tabindex="-1"></main>`;
      this._menu();
      moved = true;
    }
    this._strip();
    this.shadowRoot.querySelector(".tabs").innerHTML = TABS.map(([key, name]) => `<a href="${BASE}/${key}" data-do="go" ${key === this.tab ? 'aria-current="page"' : ""}>${name}</a>`).join("");
    if (moved === true) { this.shadowRoot.getElementById("view").innerHTML = ""; this.shadowRoot.getElementById("view").scrollTop = this.rid ? 0 : this._at?.[this.tab] || 0; }
    ({ dinners: () => this._card("dinners"), groceries: () => this._card("groceries"), recipes: () => (this.rid ? this._open() : this._recipes()), ingredients: () => this._pantry() })[this.tab]();
  }
  _draw(moved) {
    if (!this.tab) return;
    this._moved = moved === true || this._moved;
    super._draw();
  }
  /* What's pinned, on every page but its own. */
  _strip() {
    const p = pin.get(), here = !p || (!p.meal && p.recipe === this.rid);
    this.shadowRoot.getElementById("strip").innerHTML = here ? "" : `<span>Pinned: <b>${esc(p.name)}</b></span><button class="btn small" data-do="pinopen">Open</button><button class="btn small" data-do="unpinned">Unpin</button>`;
  }
  do_pinopen() { const p = pin.get(); if (!p) { this._strip(); return; } pin.back = true; go(pin.path(p)); window.dispatchEvent(new CustomEvent("family-kitchen-pin")); }
  _back() { const p = this.rid && pin.due((x) => !x.meal && x.recipe === this.rid); if (p && !this.dialog.open) this._recook(p); }
  _menu() { this.shadowRoot.querySelector(".menu")?.classList.toggle("show", !!this._slim || this._hass?.dockedSidebar === "always_hidden"); }
  _pass() { const card = this.shadowRoot.querySelector("#view > .card"); if (card) card.hass = this._hass; }
  _card(which) {
    const view = this.shadowRoot.getElementById("view");
    if (view.firstElementChild?.dataset.which === which) return;
    const card = document.createElement(`family-kitchen-app-${which}`);
    card.className = "card"; card.dataset.which = which;
    view.replaceChildren(card);
    card.hass = this._hass;
  }
  /* What the whole kitchen goes by. */
  do_settings() {
    this.form = null;
    this.show(() => {
      const s = this.view.settings, set = (k, label, about, extra) => `<label><span>${label}<span class="sub">${about}</span></span><input class="field" data-set="setting" data-k="${k}" value="${esc(s[k])}" ${extra}></label>`;
      const number = 'type="number" inputmode="decimal" min="0" step="any"';
      return `<div class="sheet"><header><h1 id="dt">Kitchen settings</h1><button class="btn small" data-do="close">Close</button></header><div class="sets">
        ${set("brand", "Usual brand", "Bought for everything that has no brand of its own", 'maxlength="60"')}${set("servings", "How much you eat", "Servings at one dinner, for all of you together", number)}
        ${set("dinner_time", "Dinner time", "For the reminder to start cooking", 'type="time"')}${set("stale_days", "Prices are good for", "Days, before Duet looks them up again", 'type="number" inputmode="numeric" min="1" max="365" step="1"')}</div>
        ${this.view.admin ? `<h2>Prices Duet wrote down earlier</h2><p class="sub">Load meijer-research.csv or brand-choices.csv, if Duet kept one before it could save prices here.</p><button class="btn small" style="margin-top:10px" data-do="pricefile">Load Duet's file</button><input type="file" accept=".csv,text/csv,text/plain" hidden data-prices>` : ""}</div>`;
    });
  }
  async set_setting({ k }, value, el) {
    if (!value) { el.value = this.view.settings[k]; return; }
    const { ok } = await this.call("settings", { changes: { [k]: k === "servings" ? Number(value) : k === "stale_days" ? Math.round(Number(value)) : value } });
    if (ok) this.toast("Saved."); else el.value = this.view.settings[k];
  }
  do_pricefile() { this.dialog.querySelector("[data-prices]").click(); }
  async _prices(input) {
    const file = input.files[0];
    if (!file) return;
    const text = await file.text();
    input.value = "";
    const { ok, result } = await this.call("load_research", { text });
    if (!ok) return;
    const left = [...result.skipped, ...result.unread.map((x) => `The size of ${x} couldn't be read`)];
    this.show(() => `<div class="sheet"><header><h1 id="dt">${count(result.rows, result.kind === "brands" ? "brand choice" : "price")} loaded</h1><button class="btn small" data-do="close">Close</button></header>${left.length ? `<p>These need a look:</p><ul>${left.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p>Everything in the file was read.</p>`}</div>`);
  }
  do_sidebar() { this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })); }
  do_go(_, el) { const view = this.shadowRoot.getElementById("view"); if (!this.rid) (this._at ||= {})[this.tab] = view.scrollTop; go(el.getAttribute("href")); }

  /* Swapping in fresh HTML without losing what someone is typing. */
  _paint(el, html) {
    // Leaving a field by tapping a button redraws the page. Wait for the tap, or the button is gone before it counts.
    if (this._down) { this._later.set(el, html); return; }
    const on = this.shadowRoot.activeElement, key = el.contains(on) ? on.dataset.key : null;
    const typed = key && "value" in on && on.type !== "checkbox" ? { value: on.value, was: on.dataset.was ?? on.defaultValue, dirty: on.value !== on.defaultValue, from: on.selectionStart, to: on.selectionEnd } : null;
    this._painting = true;
    el.innerHTML = html;
    this._painting = false;
    if (key) {
      const back = el.querySelector(`[data-key="${CSS_escape(key)}"]`);
      if (back) {
        if (typed?.dirty && "value" in back) { back.value = typed.value; if (back.defaultValue !== typed.was) back.dataset.was = typed.was; }
        back.focus({ preventScroll: true });
        if (typed && back.type !== "number") try { back.setSelectionRange(typed.from, typed.to); } catch { /* not a text field */ }
      }
    }
    el.querySelectorAll("textarea.ed").forEach(grow);
  }
  _click(e) {
    const el = e.target.closest("a[data-do]");
    if (el) { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); }
    if (this.pop && !this.popper.contains(e.target)) { const same = e.target.closest("[data-key]")?.dataset.key === this.pop.key; this._shut(); if (same || e.target === this.shade) return; }
    super._click(e);
  }
  _change(e) {
    const el = e.target;
    if (el.dataset.pick !== undefined) this._tick(el);
    else if (el.matches("[data-prices]")) this._prices(el);
    else super._change(e);
  }
  _input(e) {
    if (e.target.matches("textarea.ed")) grow(e.target);
    if (e.target.id === "find") { this.find = e.target.value; this._list(); return; }
    if (e.target.dataset.popfind !== undefined) { this.pop.typed = e.target.value; this.popper.querySelector(".opts").innerHTML = this.pop.list(); return; }
    super._input(e);
  }
  _key(e) {
    const el = e.target;
    if (e.key === "Escape") {
      if (this.pop) { e.preventDefault(); e.stopPropagation(); const key = this.pop.key; this._shut(); this.shadowRoot.querySelector(`[data-key="${CSS_escape(key)}"]`)?.focus(); }
      else if (el.matches?.(".ed")) { el.value = el.defaultValue; delete el.dataset.was; if (this.draft) { this.draft = null; this._show(); } else el.blur(); }
      return;
    }
    if (el.closest?.("#pop") && e.key === "Enter" && el.matches("input")) { e.preventDefault(); this.pop.enter?.(el.value.trim()); return; }
    if (!el.matches?.(".ed")) return;
    const many = el.dataset.i !== undefined;
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && el.dataset.f !== "about") {
      e.preventDefault();
      if (!many) { el.blur(); return; }
      const at = Number(el.dataset.i), empty = !el.value.trim();
      if (empty && el.dataset.draft !== undefined) { this.draft = null; this._show(); return; }
      this._next = { f: el.dataset.f, i: at + 1 };
      el.blur();
    } else if (e.key === "Backspace" && many && !el.value) {
      e.preventDefault();
      const f = el.dataset.f, at = Number(el.dataset.i);
      if (el.dataset.draft !== undefined) { this.draft = null; this._show(); } else el.blur();
      setTimeout(() => this._focus(`${f}:${Math.max(0, at - 1)}`), 250);
    }
  }
  _focus(key) { const el = this.shadowRoot.querySelector(`[data-key="${CSS_escape(key)}"]`); if (el) { el.focus(); el.setSelectionRange?.(el.value.length, el.value.length); } }

  /* Saving, and taking it back. */
  async save(type, data, said) {
    const { ok, result } = await this.call(type, data);
    if (!ok) return null;
    const text = [said, result?.said].filter(Boolean).join(" ");
    if (text) this.toast(text, result?.undo ? { label: "Undo", run: () => this._undo(result.undo) } : null);
    return result || {};
  }
  async _undo(undo) { const { ok } = await this.call("undo", { undo }); if (ok) { this.draft = null; this.toast("Changed back."); } }

  /* The little window. pop = {key, title, body(), and what its controls do}. */
  _popup(key, pop) {
    this.pop = { key, typed: "", ...pop };
    this.popper.setAttribute("aria-label", pop.title);
    this.popper.innerHTML = this.pop.body();
    this.popper.hidden = false;
    this.shade.classList.add("show");
    this._anchor()?.setAttribute("aria-expanded", "true");
    this._place();
    (this.popper.querySelector("[autofocus]") || (this._small() ? null : this.popper.querySelector("input, button")))?.focus();
  }
  _anchor() { return this.pop && this.shadowRoot.querySelector(`[data-key="${CSS_escape(this.pop.key)}"]`); }
  _place() {
    if (!this.pop || this._small()) return;
    const a = this._anchor()?.getBoundingClientRect(), p = this.popper;
    if (!a) return;
    const h = p.offsetHeight, w = p.offsetWidth, low = a.bottom + 4 + h > innerHeight - 8;
    p.style.left = `${Math.max(8, Math.min(a.left, innerWidth - w - 8))}px`;
    p.style.top = `${low ? Math.max(8, Math.min(a.top - h - 4, innerHeight - h - 8)) : a.bottom + 4}px`;
  }
  _shut() {
    if (!this.pop) return;
    this._anchor()?.removeAttribute("aria-expanded");
    this.pop = null;
    this.popper.hidden = true; this.popper.innerHTML = "";
    this.shade.classList.remove("show");
  }
  /* Choosing from a list, one or several, and adding a new name where that's allowed. */
  _choices(key, { title, options, on, several, create, none, pick }) {
    const pop = {
      title,
      list: () => {
        const typed = pop.now().typed.trim(), low = typed.toLowerCase(), all = options.map((o) => (Array.isArray(o) ? o : [o, o]));
        const rows = all.filter(([, t]) => t.toLowerCase().includes(low)).map(([v, t]) => `<button class="o" data-do="choose" data-v="${esc(v)}" aria-pressed="${pop.on.includes(v)}">${pop.plain ? esc(t) : pill(t)}</button>`).join("");
        const fresh = create && typed && !all.some(([v]) => v.toLowerCase() === low) ? `<button class="o" data-do="choose" data-v="${esc(typed)}">Add ${pill(typed)}</button>` : "";
        return rows + fresh + (none && !typed && pop.on.length ? `<button class="o" data-do="choose" data-v=""><span class="sub">${esc(none)}</span></button>` : "");
      },
      now: () => this.pop || pop,
      body: () => `<h3>${esc(title)}</h3>${create ? `<input class="field" data-popfind placeholder="Find, or type a new one" aria-label="Find, or type a new one" autocomplete="off" maxlength="40">` : ""}<div class="opts">${pop.list()}</div>${several ? `<div class="acts"><button class="btn small" data-do="done">Done</button></div>` : ""}`,
      enter: (text) => { const first = this.popper.querySelector(".opts .o"); if (text && first) first.click(); },
      choose: (v) => {
        if (!several) { this._shut(); pick(v || null); return; }
        pop.on = this.pop.on = !v ? [] : pop.on.includes(v) ? pop.on.filter((x) => x !== v) : [...pop.on, v];
        if (v && !options.some((o) => (Array.isArray(o) ? o[0] : o) === v)) options = [...options, v];
        this.pop.typed = "";
        const box = this.popper.querySelector("[data-popfind]"); if (box) box.value = "";
        this.popper.querySelector(".opts").innerHTML = pop.list();
        pick(pop.on);
      },
      on: [...on], plain: title === LABELS.batch, typed: "",
    };
    this._popup(key, pop);
  }
  do_choose({ v }) { this.pop?.choose(v); }
  do_done() { this._shut(); }
  /* Typing one value. */
  _type(key, { title, value, number, after, hint, save, empty = true }) {
    const send = (text) => {
      if (!text && !empty) { this.toast(`${title} can't be empty.`); return; }
      if (number && text && !(Number(text) > 0 || (empty && Number(text) === 0))) { this.toast("Fill in a number."); return; }
      this._shut();
      if (text !== String(value ?? "")) save(number ? (text === "" ? null : Number(text)) : text || null);
    };
    this._popup(key, { title, body: () => `<h3>${esc(title)}${after ? `, in ${esc(after)}` : ""}</h3><input class="field" autofocus ${number ? 'type="number" inputmode="decimal" min="0" step="any"' : ""} value="${esc(value ?? "")}" aria-label="${esc(title)}">${hint ? `<p class="sub">${esc(hint)}</p>` : ""}<div class="acts"><button class="btn small go" data-do="typed">Save</button><button class="btn small" data-do="done">Cancel</button></div>`, enter: send, typed: "" });
    this.popper.querySelector("input").select();
  }
  do_typed() { this.pop?.enter(this.popper.querySelector("input").value.trim()); }

  _known(field) {
    const base = { tier: TIERS, effort: EFFORTS, meal_types: MEALS, protein: PROTEINS }[field];
    if (field === "tier" || field === "effort") return base;
    const used = new Set(this.view.recipes.flatMap((r) => r[field] || []).filter(Boolean));
    return [...base.filter((x) => used.has(x) || field === "meal_types"), ...[...used].filter((x) => !base.includes(x)).sort(natural.compare)];
  }
  /* One recipe field, from the table or from the recipe itself. */
  _edit(key, r, field) {
    const save = (value) => this.save("edit_recipe", { recipe: r.id, changes: { [field]: value } }, `${r.name}: ${LABELS[field].toLowerCase()} saved.`);
    if (field === "servings") this._type(key, { title: LABELS.servings, value: r.servings, number: true, save, hint: r.servings ? "" : "It can't go on a shopping list until this is filled in." });
    else if (field === "total_time" || field === "source") this._type(key, { title: LABELS[field], value: r[field], save });
    else if (field === "batch") this._choices(key, { title: LABELS.batch, options: BATCHES, on: [r.batch || "Whole recipe"], pick: (v) => v && save(v) });
    else if (field === "meal_types") this._choices(key, { title: LABELS.meal_types, options: this._known(field), on: r.meal_types || [], several: true, create: true, pick: save });
    else this._choices(key, { title: LABELS[field], options: this._known(field), on: r[field] ? [r[field]] : [], create: field === "protein", none: field === "tier" ? "" : "Leave it empty", pick: (v) => (v || field !== "tier") && save(v) });
  }
  do_cell({ id, f, key }) { const r = this.rid ? this.r : this.view.recipes.find((x) => x.id === id); if (r) this._edit(key, r, f); }

  /* Recipes */
  _recipes() {
    const view = this.shadowRoot.getElementById("view");
    if (view.dataset.on !== "recipes" || !view.querySelector("#list")) {
      view.dataset.on = "recipes";
      view.innerHTML = `<div class="in"><div class="tools"><h1>Recipes</h1><input class="field find" id="find" type="search" placeholder="Search by name or ingredient" aria-label="Search by name or ingredient" value="${esc(this.find)}"><div class="seg" role="group" aria-label="Show as">${[["table", this._small() ? "Rows" : "Table"], ["gallery", "Gallery"]].map(([k, t]) => `<button data-do="look" data-v="${k}" aria-pressed="${this.look === k}">${t}</button>`).join("")}</div><button class="btn go push" data-do="newrecipe" data-key="newrecipe">New recipe</button></div><div class="tools" id="filters"></div><div id="fresh"></div><div id="list"></div><div class="acts" id="foot"></div></div><div id="act"></div>`;
      if (this._at?.recipes) requestAnimationFrame(() => { view.scrollTop = this._at.recipes; });
    }
    this._list();
  }
  _found() {
    const f = this.filter, words = this.find.toLowerCase().split(/\s+/).filter(Boolean);
    const fits = (r) => ["tier", "effort", "protein"].every((k) => !f[k].length || f[k].includes(r[k])) && (!f.meal_types.length || f.meal_types.some((m) => (r.meal_types || []).includes(m))) && (!f.look || this._needs(r))
      && words.every((w) => `${r.name} ${r.protein || ""} ${(r.meal_types || []).join(" ")} ${r.items.join(" ")}`.toLowerCase().includes(w));
    const [by, way] = this.sort, order = { tier: TIERS, effort: EFFORTS };
    const value = (r) => (by === "cooked" ? r.history?.cooked || 0 : by === "cost" ? (r.cost?.known ? r.cost.total : 1e9) : by === "total_time" ? minutes(r.total_time) : by === "servings" ? r.servings || 0 : order[by] ? (order[by].indexOf(r[by]) + 9) % 9 : by === "meal_types" ? (r.meal_types || []).join(", ") : r[by] || "~");
    return this.view.recipes.filter(fits).sort((a, b) => { const x = value(a), y = value(b); return (typeof x === "number" ? (x === y ? 0 : x - y) : natural.compare(x, y)) * way || natural.compare(a.name, b.name); });
  }
  _needs(r) { return !r.servings || r.missing || r.warnings || r.review; }
  _flags(r) { return [!r.servings && "Needs servings", r.missing && `${count(r.missing, "ingredient")} not bought`, r.warnings && `${count(r.warnings, "amount")} to check`, r.review && `${r.review.new ? "Added" : "Changed"} by ${r.review.by}`].filter(Boolean).join(", "); }
  _list() {
    if (this.tab === "ingredients") { this._items(); return; }
    const view = this.shadowRoot.getElementById("view"), f = this.filter, needs = this.view.recipes.filter((r) => this._needs(r)).length;
    const some = ["tier", "meal_types", "effort", "protein"];
    this._paint(view.querySelector("#filters"), some.map((k) => `<button class="btn small ${f[k].length ? "on" : ""}" data-do="filter" data-f="${k}" data-key="filter:${k}" aria-label="Show only: ${LABELS[k]}">${LABELS[k]}${f[k].length ? `: ${esc(f[k].join(", "))}` : ""}</button>`).join("")
      + (needs || f.look ? `<button class="btn small ${f.look ? "on" : ""}" data-do="needs" aria-pressed="${f.look}">Needs a look (${needs})</button>` : "")
      + (f.look || some.some((k) => f[k].length) ? `<button class="linkish" data-do="unfilter">Clear filters</button>` : ""));
    const rows = this._found();
    for (const id of this.sel) if (!rows.some((r) => r.id === id)) this.sel.delete(id);
    const said = `<p class="sub" style="margin-bottom:8px">${count(rows.length, "recipe")}</p>`;
    const href = (r) => `href="${BASE}/recipes/${r.id}" data-do="go"`;
    const tags = (r) => `<span class="pills">${[r.tier, ...(r.meal_types || []), r.effort && null].filter(Boolean).map(pill).join("")}</span>`;
    let html;
    if (!rows.length) html = `<p class="sub">Nothing matches. Clear a filter or try another word.</p>`;
    else if (this.look === "gallery") html = `${said}<ul class="gallery">${rows.map((r) => `<li><a class="tile" ${href(r)}>${this._img(r.photo, "512x512") || blank(r)}<div><b>${esc(r.name)}</b>${tags(r)}${this._needs(r) ? `<p class="flag" style="margin-top:8px">${esc(this._flags(r))}</p>` : ""}</div></a></li>`).join("")}</ul>`;
    else if (this._small()) html = `${said}<ul>${rows.map((r) => `<li><a class="row" ${href(r)}><div><b>${esc(r.name)}</b>${tags(r)}${this._needs(r) ? `<p class="flag" style="margin-top:4px">${esc(this._flags(r))}</p>` : ""}</div>${this._img(r.photo, "256x256")}</a></li>`).join("")}</ul>`;
    else html = `${said}${this._table(rows, href)}`;
    this._paint(view.querySelector("#list"), html);
    const trash = this.view.trash.length;
    this._paint(view.querySelector("#foot"), `<button class="btn small slim" data-do="settings">Kitchen settings</button>${trash ? `<button class="btn small" data-do="trash">Recently deleted (${trash})</button>` : ""}${this.view.admin ? `<button class="btn small" data-do="save">Save a copy of everything</button>` : ""}`);
    this._bulk();
    if (this.pop) this._anchor()?.setAttribute("aria-expanded", "true");
  }
  _table(rows, href) {
    const cols = [["name", "Name"], ["tier", "List"], ["meal_types", "Meal"], ["effort", "Effort"], ["protein", "Main ingredient"], ["servings", "Serves"], ["total_time", "Time"], ["cost", "Costs"], ["cooked", "Cooked"]];
    const all = rows.length && rows.every((r) => this.sel.has(r.id));
    const none = `<span class="none">Add</span>`;
    const cell = (r, f, html) => `<td><button class="cell" data-do="cell" data-id="${r.id}" data-f="${f}" data-key="${r.id}:${f}" aria-label="${esc(`${LABELS[f]} of ${r.name}`)}">${html || none}</button></td>`;
    return `<table><thead><tr><th style="width:48px"><label class="box"><input type="checkbox" data-pick="*" data-key="pick:*" ${all ? "checked" : ""} aria-label="Select all ${rows.length}"></label></th>${cols.map(([k, t]) => `<th ${this.sort[0] === k ? `aria-sort="${this.sort[1] > 0 ? "ascending" : "descending"}"` : ""}><button data-do="sort" data-k="${k}">${t}</button></th>`).join("")}</tr></thead><tbody>
      ${rows.map((r) => `<tr class="${this.sel.has(r.id) ? "sel" : ""}"><td><label class="box"><input type="checkbox" data-pick="${r.id}" data-key="pick:${r.id}" ${this.sel.has(r.id) ? "checked" : ""} aria-label="Select ${esc(r.name)}"></label></td>
        <td><a class="namecell" ${href(r)}>${this._img(r.photo, "256x256") || blank(r)}<div><span>${esc(r.name)}</span>${this._needs(r) ? `<div class="flag" style="font-weight:400;font-size:14px">${esc(this._flags(r))}</div>` : ""}</div></a></td>
        ${cell(r, "tier", pill(r.tier))}${cell(r, "meal_types", (r.meal_types || []).length ? `<span class="pills">${r.meal_types.map(pill).join("")}</span>` : "")}${cell(r, "effort", r.effort && pill(r.effort))}${cell(r, "protein", r.protein && pill(r.protein))}${cell(r, "servings", r.servings && num(r.servings))}${cell(r, "total_time", esc(r.total_time || ""))}
        <td style="padding:0 10px;font-variant-numeric:tabular-nums" class="sub">${r.cost?.known ? `${dollars(r.cost.total)}${r.servings ? `<div style="font-size:14px">${dollars(r.cost.total / r.servings)} each</div>` : ""}` : ""}</td>
        <td style="padding:0 10px" class="sub">${r.history?.cooked ? count(r.history.cooked, "time") : ""}</td></tr>`).join("")}</tbody></table>`;
  }
  do_look({ v }) { this.look = v; remember("view", v); this.shadowRoot.querySelectorAll(".seg button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.v === v)); this._list(); }
  do_sort({ k }) { const s = this.tab === "ingredients" ? "isort" : "sort"; this[s] = [k, this[s][0] === k ? -this[s][1] : k === "cooked" ? -1 : 1]; if (s === "sort") remember("sort", this.sort); this._list(); }
  do_filter({ f, key }) { this._choices(key, { title: LABELS[f], options: this._known(f), on: this.filter[f], several: true, none: "Show all", pick: (v) => { this.filter[f] = v; this._list(); this._place(); } }); }
  do_needs() { this.filter.look = !this.filter.look; this._list(); }
  do_unfilter() { this.filter = { tier: [], meal_types: [], effort: [], protein: [], look: false }; this.aisle = []; this.waiting = null; this._list(); }
  _tick(el) {
    const id = el.dataset.pick, rows = this._found();
    if (id === "*") rows.forEach((r) => (el.checked ? this.sel.add(r.id) : this.sel.delete(r.id)));
    else if (el.checked) this.sel.add(id); else this.sel.delete(id);
    this._list();
  }
  _bulk() {
    const box = this.shadowRoot.getElementById("act");
    if (box) this._paint(box, this.sel.size ? `<div class="act"><b>${count(this.sel.size, "recipe")} selected</b>${["tier", "meal_types", "effort", "protein"].map((k) => `<button class="btn small" data-do="many" data-f="${k}" data-key="many:${k}">${LABELS[k]}</button>`).join("")}<button class="btn small" data-do="unselect">Clear</button></div>` : "");
  }
  do_unselect() { this.sel.clear(); this._list(); }
  do_many({ f, key }) {
    const recipes = [...this.sel], rows = this.view.recipes.filter((r) => this.sel.has(r.id)), said = `${count(recipes.length, "recipe")} changed.`;
    if (f === "meal_types") {
      const on = this._known(f).filter((m) => rows.every((r) => (r.meal_types || []).includes(m)));
      let had = on;
      this._choices(key, { title: "Meal, for all of them", options: this._known(f), on, several: true, create: true, pick: async (now) => {
        const added = now.find((m) => !had.includes(m)), gone = had.find((m) => !now.includes(m)); had = now;
        await this.save("edit_recipes", { recipes, meal: { name: added || gone, on: !!added } }, said);
      } });
    } else {
      const same = rows.every((r) => r[f] === rows[0][f]) && rows[0][f];
      this._choices(key, { title: `${LABELS[f]}, for all of them`, options: this._known(f), on: same ? [same] : [], create: f === "protein", none: f === "tier" ? "" : "Leave it empty", pick: (v) => (v || f !== "tier") && this.save("edit_recipes", { recipes, changes: { [f]: v } }, said) });
    }
  }
  do_newrecipe({ key }) {
    this._type(key, { title: "Name of the recipe", empty: false, save: async (name) => { const made = await this.save("new_recipe", { name }); if (made) go(`${BASE}/recipes/${made.id}`); } });
  }
  do_trash() {
    this.show(() => this.view.trash.length ? `<div class="sheet"><header><h1 id="dt">Recently deleted</h1><button class="btn small" data-do="close">Close</button></header><p class="sub">The last 30 stay here.</p><ul>${this.view.trash.map((t) => `<li class="step"><span style="flex:1 1 240px"><b style="font-weight:500">${esc(t.name)}</b> <span class="sub">${esc(t.by)}, ${shortDate(t.at.slice(0, 10))}</span></span><button class="btn small" data-do="restore" data-id="${t.id}">Bring it back</button></li>`).join("")}</ul></div>` : null);
  }
  async do_restore({ id }) { this._gone = null; const { ok } = await this.call("restore_recipe", { recipe: id }); if (ok) this.toast("It's back in your recipes."); }

  /* One recipe */
  async _open() {
    const id = this.rid;
    if (this._gone === id) return;
    const { ok, result } = await this.call("recipe", { recipe: id });
    if (this.rid !== id) return;
    if (!ok) { go(`${BASE}/recipes`, true); return; }
    this.r = result;
    this._show();
  }
  _show() {
    const view = this.shadowRoot.getElementById("view"), r = this.r;
    if (!r || !this.rid) return;
    view.dataset.on = "recipe";
    if (!view.querySelector("#rec")) view.innerHTML = `<div class="in" id="rec"></div>`;
    this._paint(view.querySelector("#rec"), this._page(r));
    if (this._next) { const { f, i } = this._next; this._next = null; this.draft = { f, i, head: false }; this._show(); this._focus(`${f}:new`); return; }
    if (this.pop) { this._anchor()?.setAttribute("aria-expanded", "true"); this._place(); }
  }
  _ed(f, value, { key = f, label = LABELS[f], hint = "Empty", cls = "", i, draft, number } = {}) {
    const at = i === undefined ? "" : `data-i="${i}"`;
    if (number) return `<input class="ed ${cls}" type="number" inputmode="decimal" min="0" step="any" data-f="${f}" data-key="${esc(key)}" ${at} aria-label="${esc(label)}" placeholder="${esc(hint)}" value="${esc(value ?? "")}">`;
    return `<textarea class="ed ${cls}" rows="1" data-f="${f}" data-key="${esc(key)}" ${at} ${draft ? "data-draft" : ""} aria-label="${esc(label)}" placeholder="${esc(hint)}">${esc(value ?? "")}</textarea>`;
  }
  _page(r) {
    const warn = new Map(r.warnings.map((w) => [w.line, w.text])), missing = new Map(r.missing.map((m) => [m.text, m])), ignored = new Set(r.ignored || []);
    const val = (f, html) => `<button class="val" data-do="cell" data-id="${r.id}" data-f="${f}" data-key="p:${f}" aria-label="${esc(LABELS[f])}">${html || `<span class="none">Add</span>`}</button>`;
    const prop = (f, inner) => `<div class="prop"><span class="lab">${LABELS[f]}</span><div>${inner}</div></div>`;
    const url = link(r.source_link), n = r.nutrition || {};
    const chip = (at) => { const l = r.lines[at], q = l.qty == null ? "" : `${num(l.qty)}${l.unit === "count" || !l.unit ? "" : " " + l.unit} `; const pick = l.choice ? `, ${l.usual ? "usual" : "or"}` : ""; return `<button class="chip ${warn.has(at) ? "warn" : ""}" data-do="line" data-at="${at}" data-key="l:${at}">${esc(q)}${esc(l.name || "Not matched")}<span class="sub">${pick}</span></button>`; };
    const dots = (f, i) => `<button class="dots" data-do="dots" data-f="${f}" data-i="${i}" data-key="m:${f}:${i}" aria-label="More for this line">⋮</button>`;
    const ask = (at) => (warn.has(at) ? `<p class="ask">${esc(warn.get(at))} <button class="linkish" data-do="lineok" data-id="${r.id}" data-line="${at}" data-ingredient="${r.lines[at].ingredient || ""}">It's right</button></p>` : "");
    const drafted = (f, i) => (this.draft?.f === f && this.draft.i === i ? `<li class="${f === "written" ? (this.draft.head ? "headline" : "") : `text ${f}`}">${f === "steps" ? "<span></span>" : ""}${this._ed(f, "", { key: `${f}:new`, i, draft: true, label: "New line", hint: this.draft.head ? "For the sauce" : { written: "2 cups shredded cheddar", steps: "What to do next", notes: "A tip or a change" }[f] })}</li>` : "");
    const written = r.rows.map((row, i) => {
      const gone = missing.get(row.text);
      const buys = row.heading ? "" : row.lines.length ? row.lines.map(chip).join("") : gone && !ignored.has(row.text) ? `<button class="chip warn" data-do="missing" data-i="${i}" data-key="x:${i}">Not on the shopping list</button>` : `<button class="chip off" data-do="missing" data-i="${i}" data-key="x:${i}">Not bought</button>`;
      return drafted("written", i) + `<li class="${row.heading ? "headline" : ""}">${this._ed("written", row.heading ? row.text.slice(2) : row.text, { key: `written:${i}`, i, label: "Ingredient" })}<div class="buys">${buys}</div>${dots("written", i)}${row.lines.map(ask).join("")}</li>`;
    }).join("") + drafted("written", r.rows.length);
    const texts = (f) => { let step = 0; return r[f].map((text, i) => { const head = text.startsWith("# "); if (head) step = 0; return drafted(f, i) + `<li class="text ${f} ${head ? "headline" : ""}">${f === "steps" ? `<span class="n">${head ? "" : ++step}</span>` : ""}${this._ed(f, head ? text.slice(2) : text, { key: `${f}:${i}`, i, label: f === "steps" ? "Step" : "Note" })}${dots(f, i)}</li>`; }).join("") + drafted(f, r[f].length); };
    const add = (f, t) => `<button class="linkish" data-do="add" data-f="${f}">${t}</button>`;
    return `<div class="rec"><div class="head"><div class="crumbs"><a class="back" href="${BASE}/recipes" data-do="go">‹ All recipes</a><span class="push"></span>${r.steps.length ? `<button class="btn small go" data-do="cook" data-id="${r.id}">Cook it</button>` : ""}<button class="btn small" data-do="extraadd" data-id="${r.id}">Shop for it</button>${this._pin(r.id, r.name)}<button class="btn small" data-do="when" data-key="when">Plan it</button><button class="btn small" data-do="more" data-key="more" aria-label="More for this recipe">⋮</button></div>
        ${this._ed("name", r.name, { cls: "title" })}${this._ed("about", r.about, { cls: "lede", hint: "Add a description" })}
        ${r.review ? this._review(r.id, r.review) : ""}
        ${r.servings ? "" : `<div class="note warn" style="margin:12px 0 0"><p>Fill in how many it serves. Its ingredients can't go on a shopping list until then.</p></div>`}</div>
      <aside>${r.photo ? this._img(r.photo, "original", "cover") : ""}<button class="linkish" data-do="photo">${r.photo ? "Change the photo" : "Add a photo"}</button><input type="file" accept="image/*" hidden data-photo="${r.id}">
        <div class="props">${prop("tier", val("tier", pill(r.tier)))}${prop("meal_types", val("meal_types", (r.meal_types || []).length ? `<span class="pills">${r.meal_types.map(pill).join("")}</span>` : ""))}${prop("effort", val("effort", r.effort && pill(r.effort)))}${prop("protein", val("protein", r.protein && pill(r.protein)))}${prop("servings", val("servings", r.servings && num(r.servings)))}${prop("total_time", val("total_time", esc(r.total_time || "")))}${r.cost ? prop("cost", `<p style="padding:9px 8px">${dollars(r.cost.total)}${r.servings ? `, ${dollars(r.cost.total / r.servings)} a serving` : ""}${r.cost.unpriced.length ? `<span class="sub" style="display:block;font-size:15px">Without ${esc(r.cost.unpriced.length > 3 ? `${r.cost.unpriced.length} things that have no price yet` : r.cost.unpriced.join(", "))}</span>` : ""}</p>`) : ""}</div><details class="opts rest" ${this._small() && !this._rest ? "" : "open"}><summary>More about it</summary><div class="props">${prop("batch", val("batch", r.batch === "Scale to us" ? BATCHES[1][1] : BATCHES[0][1]))}
        ${prop("source", this._ed("source", r.source, { hint: "Book, page, site or person" }))}${prop("source_link", this._ed("source_link", r.source_link, { hint: "https://" }) + (url ? `<a class="linkish" style="padding:0 8px 8px;display:inline-block" href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open it</a>` : ""))}${prop("pairs_with", this._ed("pairs_with", r.pairs_with, { hint: "Sides, or what it uses up" }))}
        <div class="prop"><span class="lab">${LABELS.nutrition}</span><div class="nums">${NUTRITION.map(([k, t]) => `<label>${t}${this._ed("nutrition", n[k], { key: `n:${k}`, label: t, number: true, i: k, hint: "–" })}</label>`).join("")}</div></div>
        ${r.history?.cooked ? `<div class="prop"><span class="lab">Cooked</span><p style="padding:9px 8px">${count(r.history.cooked, "time")}${Object.entries(r.history.ratings).map(([k, v]) => `, “${esc(k)}”${v > 1 ? ` ${v} times` : ""}`).join("")}</p></div>` : ""}</div></details></aside>
      <div class="body"><section><h2>Ingredients</h2><p class="sub">On the left, the recipe's words. On the right, what gets bought.</p><ul class="lines">${written || (r.lines.length ? "" : `<li class="sub" style="padding:10px 0">None yet.</li>`)}</ul>
          <div class="more">${add("written", "Add an ingredient")}<button class="linkish" data-do="add" data-f="written" data-head="1">Add a heading</button></div>
          ${r.loose.length ? `<h2 style="font-size:17px">Also bought</h2><ul class="lines">${r.loose.map((at) => `<li><span style="padding:8px 0">${esc(r.lines[at].as_written || r.lines[at].name)}</span><div class="buys">${chip(at)}</div>${ask(at)}</li>`).join("")}</ul>` : ""}</section>
        <section><h2>Steps</h2><ol class="lines">${texts("steps")}</ol><div class="more">${add("steps", "Add a step")}<button class="linkish" data-do="add" data-f="steps" data-head="1">Add a heading</button></div>
          <h2>Notes</h2><ul class="lines">${texts("notes")}</ul>${add("notes", "Add a note")}</section></div></div>`;
  }
  /* Leaving a field saves it. */
  async _leave(el) {
    const r = this.r, { f, i, draft } = el.dataset, was = el.dataset.was ?? el.defaultValue, text = el.value.trim();
    if (!r || (text === was.trim() && draft === undefined)) { if (this._next && this.r) { this._show(); } return; }
    if (draft !== undefined && !text) { if (this.draft) { this.draft = null; this._show(); } return; }
    const one = (changes, seen) => this.save("edit_recipe", { recipe: r.id, changes, was: seen }, "Saved.");
    let done;
    if (f === "written") {
      const at = Number(i), head = draft !== undefined ? this.draft?.head : r.rows[at]?.heading, full = text && head && !text.startsWith("# ") ? `# ${text}` : text;
      this.draft = null;
      done = await this.save("edit_written", { recipe: r.id, index: at, was: draft === undefined ? (head ? `# ${was}` : was) : null, text: full || null }, text ? "Saved." : "Removed.");
    } else if (f === "steps" || f === "notes") {
      const at = Number(i), list = [...r[f]], head = draft !== undefined ? this.draft?.head : list[at]?.startsWith("# "), full = text && head && !text.startsWith("# ") ? `# ${text}` : text;
      this.draft = null;
      if (draft !== undefined) list.splice(at, 0, full); else if (full) list[at] = full; else list.splice(at, 1);
      const seen = [...r[f]]; if (draft === undefined) seen[at] = head ? `# ${was}` : was;
      done = await one({ [f]: list }, { [f]: seen });
    } else if (f === "nutrition") {
      done = await one({ nutrition: { ...r.nutrition, [i]: text ? Number(text) : null } });
    } else done = await one({ [f]: text || null, ...(f === "name" ? { name: text } : {}) }, { [f]: was || null });
    // A refused change stays visible as it is stored, so the page never shows something that isn't saved.
    if (!done) { this._next = null; if (this.shadowRoot.activeElement !== el) { el.value = el.defaultValue; delete el.dataset.was; } }
    if (this.rid === r.id) await this._open();
  }
  do_add({ f, head }) { const list = f === "written" ? this.r.rows : this.r[f]; this.draft = { f, i: list.length, head: !!head }; this._show(); this._focus(`${f}:new`); }
  do_dots({ f, i, key }) {
    const at = Number(i), list = f === "written" ? this.r.written : this.r[f];
    const rows = [at > 0 && ["up", "Move up"], at < list.length - 1 && ["down", "Move down"], ["below", "Add a line below"], ["gone", "Remove"]].filter(Boolean);
    this._popup(key, { title: "This line", body: () => `<h3>This line</h3>${rows.map(([v, t]) => `<button class="o" data-do="choose" data-v="${v}">${t}</button>`).join("")}`, choose: async (v) => {
      this._shut();
      const recipe = this.r.id, was = list[at];
      if (v === "below") { this.draft = { f, i: at + 1, head: false }; this._show(); this._focus(`${f}:new`); }
      else if (v !== "gone") await this.save("move_written", { recipe, field: f, index: at, was, to: at + (v === "up" ? -1 : 1) }, "Moved.");
      else if (f === "written") await this.save("edit_written", { recipe, index: at, was, text: null }, "Removed.");
      else await this.save("edit_recipe", { recipe, changes: { [f]: list.filter((_, x) => x !== at) }, was: { [f]: list } }, "Removed.");
    } });
  }
  do_photo() { this.shadowRoot.querySelector("#rec [data-photo]").click(); }
  do_when({ key }) { const w = this.view.week; this._popup(key, { title: "Plan it", body: () => `<h3>Week of ${shortDate(w)}</h3>${DAYS.map((d) => `<button class="o" data-do="choose" data-v="${d}">${LONG[d]}</button>`).join("")}`, choose: async (day) => { this._shut(); const { ok } = await this.call("add_meal", { recipe: this.r.id, week: w, day }); if (ok) this.toast(`Planned for ${LONG[day]}.`); } }); }
  do_more({ key }) {
    const r = this.r;
    this._popup(key, { title: "This recipe", body: () => `<h3>This recipe</h3>${r.photo ? `<button class="o" data-do="choose" data-v="photo">Remove the photo</button>` : ""}<button class="o" data-do="choose" data-v="gone">Delete the recipe</button>`, choose: async (v) => {
      this._shut();
      if (v === "photo") { await this.call("set_photo", { recipe: r.id, photo: null }); return; }
      this._gone = r.id;
      const { ok } = await this.call("delete_recipe", { recipe: r.id });
      if (!ok) { this._gone = null; return; }
      if (pin.get()?.recipe === r.id) pin.clear();
      this.rid = null; this.r = null;
      go(`${BASE}/recipes`, true);
      this.toast(`${r.name} was deleted.`, { label: "Undo", run: async () => { const back = await this.call("restore_recipe", { recipe: r.id }); this._gone = null; if (back.ok) go(`${BASE}/recipes/${r.id}`); } });
    } });
  }
  async do_extraadd({ id }) { const { ok } = await this.call("extra_add", { recipe: id }); if (ok) this.toast("Added. It's on Groceries, under Extra shopping."); }
  do_reviewundo(d) { if (d.gone) { this.call("review", { recipe: d.id, action: "undo" }).then(({ ok }) => { if (ok) { go(`${BASE}/recipes`, true); this.toast("Recipe removed."); } }); } else super.do_reviewundo(d); }

  /* What is bought for a line */
  do_line({ at, key }) {
    const i = Number(at), l = this.r.lines[i], r = this.r, unit = l.unit === "count" ? "" : l.unit;
    const same = { recipe: r.id, line: i, ingredient: l.ingredient || null };
    const act = (v, t) => `<button class="o" data-do="choose" data-v="${v}">${t}</button>`;
    const send = async (text) => { if (!(Number(text) > 0)) { this.toast("Fill in how much to shop for."); return; } this._shut(); if (Number(text) !== l.qty) await this.save("edit_line", { ...same, qty: Number(text) }, `Now shopping for ${num(Number(text))}${unit ? " " + unit : ""} ${l.name}.`); };
    this._popup(key, { title: l.name || "Shopping line", enter: send, typed: "", body: () => `<h3>Buy for this: ${esc(l.name || "nothing matched")}</h3>${l.ingredient ? `<label class="sub">Amount${unit ? `, in ${esc(unit)}` : ""}<input class="field" autofocus type="number" inputmode="decimal" min="0" step="any" value="${l.qty ?? ""}"></label><div class="acts" style="margin:0 0 6px"><button class="btn small go" data-do="typed">Save</button></div>` : ""}
      ${l.choice ? `<p class="sub">${esc(l.choice)}${l.usual ? ". Bought unless you pick another" : ""}</p>${l.usual ? "" : act("usual", "Make this the usual one")}` : act("swap", "Buy a different ingredient")}${act("version", "Offer another version, like beef or venison")}${act("off", "Take it off the shopping list")}`, choose: async (v) => {
      this._shut();
      if (v === "usual") await this.save("make_usual", same, "Saved.");
      if (v === "off") await this.save("remove_line", same, `${l.name} is off this recipe's shopping list.`);
      if (v === "swap" || v === "version") { await this.do_addline({ id: r.id, text: l.as_written || "" }); if (this.form) Object.assign(this.form, v === "swap" ? { swap: same, unit: l.unit || "count", qty: l.qty ?? "" } : { instead: String(i) }); }
    } });
  }
  do_missing({ i, key }) {
    const text = this.r.rows[Number(i)].text, m = this.r.missing.find((x) => x.text === text);
    const add = () => this.do_addline({ id: this.r.id, text, name: m?.name, ingredient: m?.ingredient, unit: m?.unit, qty: m?.qty ?? "" });
    if (!m) { add(); return; }
    this._popup(key, { title: "Not on the shopping list", body: () => `<h3>Not on the shopping list</h3><button class="o" data-do="choose" data-v="add">Add it</button><button class="o" data-do="choose" data-v="no">We never need to buy it</button>`, choose: (v) => { this._shut(); if (v === "add") add(); else this.call("ignore_missing", { recipe: this.r.id, wording: text }); } });
  }
  async do_addline(data) {
    this.open = () => (this.form ? `<div class="sheet"><h1 id="dt" style="margin-bottom:4px">${this.form.swap ? "Buy a different ingredient" : "Put it on the shopping list"}</h1>${this._form()}</div>` : null);
    await super.do_addline({ ...data, qty: data.qty === null ? "" : data.qty });
    if (this.form && !this.dialog.open) this.dialog.showModal();
  }
  async do_saveline() {
    const f = this.form;
    if (!f.swap) { await super.do_saveline(); return; }
    const qty = Number(f.qty), size = Number(f.size);
    if (!(qty > 0) || (f.isnew && !(size > 0))) { this.toast(qty > 0 ? "Fill in how much one package holds." : "Fill in how much the recipe uses."); return; }
    let id = f.ingredient;
    if (f.isnew) { const made = await this.save("new_ingredient", { new: { name: f.name, category: f.category, unit: f.unit, package_size: size, package: f.package, staple: f.staple } }); if (!made) return; id = made.id; }
    const done = await this.save("swap_line", { ...f.swap, new: id, qty }, `Now shopping for ${f.name}.`);
    if (done) { this.form = null; this.dialog.close(); }
  }

  /* Ingredients */
  async _pantry() {
    const { ok, result } = await this.call("pantry");
    if (!ok || this.tab !== "ingredients") return;
    this.pantry = result;
    const view = this.shadowRoot.getElementById("view");
    if (view.dataset.on !== "pantry" || !view.querySelector("#list")) {
      view.dataset.on = "pantry";
      view.innerHTML = `<div class="in"><div class="tools"><h1>Ingredients</h1><input class="field find" id="find" type="search" placeholder="Search ingredients" aria-label="Search ingredients" value="${esc(this.find)}"><button class="btn small slim" data-do="settings">Kitchen settings</button></div><div class="tools" id="filters"></div><div id="list"></div></div>`;
    }
    this._items();
  }
  _items() {
    const view = this.shadowRoot.getElementById("view"), words = this.find.toLowerCase().split(/\s+/).filter(Boolean), [by, way] = this.isort;
    const value = (x) => (by === "used" ? x.used.length : by === "category" ? AISLES.indexOf(x.category) : ["package_size", "on_hand"].includes(by) ? x[by] ?? -1 : by === "costs" ? x.costs ?? 1e9 : ["staple", "have_it"].includes(by) ? Number(!x[by]) : x[by] || "~");
    const is = { price: (x) => x.used.length && x.costs === null, old: (x) => x.costs !== null && x.costs_old, brand: (x) => x.brand_to_choose };
    const rows = this.pantry.filter((x) => (!this.waiting || is[this.waiting](x)) && (!this.aisle.length || this.aisle.includes(x.category)) && words.every((w) => x.name.toLowerCase().includes(w)))
      .sort((a, b) => { const x = value(a), y = value(b); return (typeof x === "number" ? x - y : natural.compare(x, y)) * way || natural.compare(a.name, b.name); });
    this._paint(view.querySelector("#filters"), `<button class="btn small ${this.aisle.length ? "on" : ""}" data-do="aisles" data-key="aisles">Aisle${this.aisle.length ? `: ${esc(this.aisle.join(", "))}` : ""}</button>${Object.entries(WAITING).map(([k, t]) => { const n = this.pantry.filter(is[k]).length; return n || this.waiting === k ? `<button class="btn small ${this.waiting === k ? "on" : ""}" data-do="waiting" data-k="${k}" aria-pressed="${this.waiting === k}">${t} (${n})</button>` : ""; }).join("")}${this.aisle.length || this.waiting ? `<button class="linkish" data-do="unfilter">Clear</button>` : ""}<span class="sub">${count(rows.length, "ingredient")}</span>`);
    const cols = [["name", "Name"], ["category", "Aisle"], ["unit", "Measured in"], ["package", "What to pick up"], ["package_size", "One holds"], ["buys", "Brand"], ["costs", "Price"], ["staple", "Always kept"], ["have_it", "In the house"], ["on_hand", "On hand"], ["keeps", "Keeps"], ["used", "Used in"]];
    const unit = (x) => (x.unit === "count" ? "" : ` ${x.unit}`);
    const cell = (x, f, html) => `<td><button class="cell" data-do="item" data-id="${x.id}" data-f="${f}" data-key="${x.id}:${f}" aria-label="${esc(`${cols.find((c) => c[0] === f)[1]}, ${x.name}`)}">${html || `<span class="none">Add</span>`}</button></td>`;
    const tick = (x, f, t) => `<td><label class="box"><input type="checkbox" data-set="flip" data-id="${x.id}" data-f="${f}" data-key="${x.id}:${f}" ${x[f] ? "checked" : ""} aria-label="${esc(`${x.name}: ${t}`)}"></label></td>`;
    this._paint(view.querySelector("#list"), rows.length ? `<table class="ingt"><thead><tr>${cols.map(([k, t]) => `<th ${by === k ? `aria-sort="${way > 0 ? "ascending" : "descending"}"` : ""}><button data-do="sort" data-k="${k}">${t}</button></th>`).join("")}</tr></thead><tbody>${rows.map((x) => `<tr>${cell(x, "name", `<b style="font-weight:500">${esc(x.name)}</b>`)}${cell(x, "category", pill(x.category))}${cell(x, "unit", x.unit === "count" ? "each" : esc(x.unit))}${cell(x, "package", esc(x.package || ""))}${cell(x, "package_size", x.package_size ? `${num(x.package_size)}${unit(x)}${x.size_checked ? "" : ` <span class="sub">guess</span>`}` : "")}${cell(x, "buys", x.brand_to_choose ? `<span class="old">${x.brands.some((b) => b.brand !== this.view.settings.brand) ? "Choose one" : "Duet is looking"}</span>` : esc(x.buys))}${cell(x, "costs", x.costs === null ? "" : `${dollars(x.costs)} <span class="sub ${x.costs_old ? "old" : ""}" style="display:block;font-size:14px">${x.costs_at ? shortDate(x.costs_at) : "no date"}</span>`)}${tick(x, "staple", "always kept")}${tick(x, "have_it", "in the house")}${cell(x, "on_hand", x.on_hand ? `${num(x.on_hand)}${unit(x)}` : "")}${cell(x, "keeps", esc(x.keeps || ""))}${cell(x, "used", x.used.length ? count(x.used.length, "recipe") : `<span class="none">Nothing</span>`)}</tr>`).join("")}</tbody></table>` : `<p class="sub">Nothing matches.</p>`);
    if (this.pop) this._anchor()?.setAttribute("aria-expanded", "true");
  }
  do_waiting({ k }) { this.waiting = this.waiting === k ? null : k; this._items(); }
  do_aisles({ key }) { this._choices(key, { title: "Aisle", options: AISLES, on: this.aisle, several: true, none: "Show all", pick: (v) => { this.aisle = v; this._items(); this._place(); } }); }
  set_flip({ id, f }, _, el) { this.save("edit_ingredient", { ingredient: id, changes: { [f]: el.checked } }).then((ok) => { if (!ok) el.checked = !el.checked; }); }
  do_item({ id, f, key }) {
    const x = this.pantry.find((p) => p.id === id), save = (value) => this.save("edit_ingredient", { ingredient: id, changes: { [f]: value } }, `${x.name} saved.`), unit = x.unit === "count" ? "" : x.unit;
    if (f === "buys" || f === "costs") { this.do_store({ id }); return; }
    if (f === "name") this._type(key, { title: "Name", value: x.name, empty: false, save });
    if (f === "category") this._choices(key, { title: "Aisle", options: AISLES, on: [x.category], pick: (v) => v && save(v) });
    if (f === "unit") this._choices(key, { title: x.used.length ? "Measured in. Recipe amounts are converted." : "Measured in", options: UNIT_NAMES, on: [x.unit], pick: (v) => v && v !== x.unit && save(v) });
    if (f === "package") this._type(key, { title: "What to pick up", value: x.package, empty: false, save, hint: "The label, such as 5 oz bag." });
    if (f === "package_size") this._type(key, { title: "One package holds", after: unit, value: x.package_size, number: true, empty: false, save: (v) => this.save("edit_ingredient", { ingredient: id, changes: { package_size: v, package: x.package || "package", size_checked: true } }, `${x.name}: size saved. Check that “${x.package}” still fits.`) });
    if (f === "on_hand") this._type(key, { title: "On hand", after: unit, value: x.on_hand, number: true, save });
    if (f === "keeps") this._choices(key, { title: "Keeps", options: KEEPS, on: x.keeps ? [x.keeps] : [], none: "Leave it empty", pick: save });
    if (f === "used") this._popup(key, { title: "Used in", body: () => `<h3>Used in</h3>${x.used.map((r) => `<a class="o" style="color:inherit;text-decoration:none" href="${BASE}/recipes/${r.id}" data-do="go">${esc(r.name)}</a>`).join("") || `<p>No recipe uses it.</p><button class="o" data-do="choose" data-v="gone">Delete ${esc(x.name)}</button>`}`, choose: async () => { this._shut(); await this.save("delete_ingredient", { ingredient: id }, `${x.name} was deleted.`); } });
  }
}
const grow = (el) => { el.style.height = "auto"; el.style.height = `${el.scrollHeight}px`; };
const CSS_escape = (key) => CSS_ESCAPER(String(key));
const CSS_ESCAPER = (text) => window.CSS.escape(text);

define("family-kitchen-panel", FamilyKitchenPanel);
