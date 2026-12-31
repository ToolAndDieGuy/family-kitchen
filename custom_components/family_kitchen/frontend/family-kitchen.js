/* Family Kitchen dashboard cards: dinners, groceries, recipes.
 *
 * Plain custom elements, no build step. Each card draws from one live overview
 * sent by the integration; every tap goes back as a command and the answer
 * arrives as a fresh overview, so the wall and the phones always agree.
 */

import { pinned } from "./pin.js";

const { pin, screenOn } = pinned;
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const LONG = { Mon: "Monday", Tue: "Tuesday", Wed: "Wednesday", Thu: "Thursday", Fri: "Friday", Sat: "Saturday", Sun: "Sunday" };
const EFFORTS = ["Low", "Medium", "High"];
const UNIT_NAMES = [["count", "count (each)"], ["oz", "oz"], ["lb", "lb"], ["cup", "cup"], ["tbsp", "tbsp"], ["tsp", "tsp"], ["clove", "clove"], ["stalk", "stalk"], ["scoop", "scoop"]];
const AISLES = ["Produce", "Meat", "Dairy & eggs", "Bakery", "Pasta & grains", "Jars & cans", "Sauces & oils", "Spices & baking", "Frozen", "Drinks"];
const TIERS = ["Favorites", "To try", "Bulk"];
const RATINGS = ["Make again", "Fine", "Skip it"];

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const num = (v) => String(Math.round(v * 100) / 100);
const dollars = (v) => `$${Math.abs(v).toFixed(2)}`;
/* What a change does to the week's total. */
const change = (v) => (Math.abs(v) < 0.005 ? "no change in cost" : `${dollars(v)} ${v > 0 ? "more" : "less"}`);
const count = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
// A line that starts with "# " names a part of the recipe, such as "For the dough".
const part = (line) => (line.startsWith("# ") ? `<li class="part">${esc(line.slice(2))}</li>` : `<li>${esc(line)}</li>`);
const link = (url) => (/^https?:\/\//i.test(url || "") ? url : null);
const addDays = (iso, n) => {
  const d = new Date(iso + "T12:00:00");
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
};
const shortDate = (iso) => new Date(iso + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });
const UNITS = { count: "", clove: "clove", stalk: "stalk", scoop: "scoop", cup: "cup" };
const amount = (n, unit) => {
  const word = UNITS[unit] ?? unit ?? "";
  return `${num(n)}${word ? " " + word + (word.length > 4 || word === "cup" ? (n > 1 ? "s" : "") : "") : ""}`;
};

const CSS = `
:host { display: block; color: var(--primary-text-color); --line: var(--divider-color, rgba(127,127,127,.3)); --soft: var(--secondary-text-color); --pick: var(--primary-color); --warn: var(--warning-color, #c77700); --bad: var(--error-color, #c62828); font-size: 16px; line-height: 1.4; }
* { box-sizing: border-box; }
h1, h2, h3, p, ul, ol { margin: 0; padding: 0; }
ul, ol { list-style: none; }
button, input, select { font: inherit; color: inherit; }
button { cursor: pointer; background: none; border: 0; text-align: left; }
button:disabled { opacity: .45; cursor: default; }
:focus-visible { outline: 3px solid var(--pick); outline-offset: 2px; border-radius: 6px; }
.page { padding: clamp(12px, 2vw, 28px); max-width: 1900px; margin: 0 auto; }
.top { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 20px; margin-bottom: 20px; }
.top h1 { font-size: clamp(24px, 2.2vw, 34px); font-weight: 500; line-height: 1.15; margin-right: auto; text-wrap: balance; }
.sub { color: var(--soft); }
.btn { min-height: 48px; padding: 10px 18px; border-radius: 10px; border: 1px solid var(--line); font-weight: 500; text-align: center; }
.btn.go { background: var(--pick); border-color: var(--pick); color: var(--on-pick, #fff); }
.btn.on { border-color: var(--pick); box-shadow: inset 0 0 0 1px var(--pick); }
.btn.small { min-height: 44px; padding: 8px 14px; }
.note { padding: 14px 16px; border-left: 4px solid var(--pick); background: var(--secondary-background-color); margin-bottom: 20px; }
.note.warn { border-color: var(--warn); } .note.bad { border-color: var(--bad); }
.note h2, .sheet .note h2 { font-size: 18px; font-weight: 500; margin: 0; }
.note li { padding: 4px 0; }
.note .btn { margin-top: 10px; }
.linkish { color: var(--pick); text-decoration: underline; text-underline-offset: 3px; min-height: 44px; padding: 6px 0; }
.toast { position: fixed; left: 50%; bottom: 28px; transform: translateX(-50%); z-index: 20; background: var(--primary-text-color); color: var(--primary-background-color); padding: 14px 20px; border-radius: 10px; width: max-content; max-width: min(560px, 94vw); }

/* Dinners */
.week { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); border-top: 1px solid var(--line); }
.day { padding: 14px 12px 20px; border-right: 1px solid var(--line); min-width: 0; }
.day:last-child { border-right: 0; }
.day.today { background: var(--secondary-background-color); }
.day > h2 { font-size: 18px; font-weight: 500; display: flex; justify-content: space-between; gap: 8px; margin-bottom: 12px; white-space: nowrap; }
.day > h2 span { color: var(--soft); font-weight: 400; }
.picked { display: block; width: 100%; background: var(--pick); color: var(--on-pick, #fff); border-radius: 12px; padding: 14px; margin-bottom: 8px; min-height: 104px; overflow-wrap: anywhere; }
.picked b { display: block; font-size: 20px; line-height: 1.2; font-weight: 500; }
.picked i { font-style: normal; display: block; margin-top: 8px; font-size: 15px; }
.picked.done { background: transparent; color: inherit; border: 1px solid var(--line); }
.picked.carry { background: transparent; color: inherit; border: 2px dashed var(--pick); }
.empty { border: 2px dashed var(--line); border-radius: 12px; padding: 14px; min-height: 104px; color: var(--soft); display: flex; align-items: center; margin-bottom: 8px; }
.option { display: block; width: 100%; padding: 11px 2px; border-bottom: 1px solid var(--line); min-height: 48px; overflow-wrap: anywhere; }
.option span { display: block; color: var(--soft); font-size: 14px; }

/* Click a dinner to read it, hold and drag it to a day */
[data-drag] { cursor: grab; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; touch-action: manipulation; }
[data-drag] img { pointer-events: none; }
@media (hover: hover) { .option:hover { background: var(--secondary-background-color); } }
[data-drag].lifted { opacity: .35; }
.dragging, .dragging * { cursor: grabbing !important; }
.spot { border-radius: 14px; }
.dragging .spot { outline: 2px dashed var(--line); outline-offset: 3px; }
.dragging .spot.over { outline: 3px solid var(--pick); }
.day.over { background: hsl(from var(--pick) h s l / .14); }
#ghost { position: fixed; left: 0; top: 0; z-index: 30; pointer-events: none; width: max-content; max-width: min(270px, 70vw); padding: 12px 16px; border-radius: 12px; background: var(--pick); color: var(--on-pick, #fff); box-shadow: 0 12px 34px rgba(0,0,0,.45); font-size: 18px; line-height: 1.25; font-weight: 500; }
#ghost span { display: block; margin-top: 4px; font-size: 15px; font-weight: 400; }
#strip { display: none; }

.opts summary { min-height: 48px; display: flex; align-items: center; justify-content: space-between; color: var(--soft); cursor: pointer; }
.opts summary::after { content: ""; width: 9px; height: 9px; border: solid var(--soft); border-width: 0 2px 2px 0; transform: rotate(45deg); margin: 0 6px 4px; }
.opts[open] summary::after { transform: rotate(-135deg); margin: 4px 6px 0; }
@media (min-width: 1600px) { .picked, .empty { min-height: 150px; } .picked b { font-size: 24px; } .picked i { font-size: 17px; } .option { font-size: 18px; } }

/* What the week comes to. It stays in sight while you plan. */
.tally { position: sticky; top: 0; z-index: 3; display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 12px; padding: 10px 0; margin: -10px 0 10px; background: var(--primary-background-color); }
.tally b { font-size: 26px; font-weight: 500; font-variant-numeric: tabular-nums; }
.tally .moved { font-weight: 500; padding: 2px 10px; border-radius: 8px; background: var(--secondary-background-color); font-variant-numeric: tabular-nums; animation: settle .3s ease-out; }
@keyframes settle { from { transform: translateY(6px); opacity: 0; } }
@media (prefers-reduced-motion: reduce) { .tally .moved { animation: none; } }

/* How much of a recipe to make */
.much { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; }
.much .btn { text-align: left; min-width: 150px; line-height: 1.35; } .much .btn b { display: block; font-weight: 500; font-size: 18px; } .much .btn span { font-weight: 400; font-size: 15px; color: var(--soft); display: block; }
.was { color: var(--soft); font-size: .84em; display: block; }

/* What the store sells */
.brands { display: grid; gap: 8px; margin-top: 8px; }
.brands .btn { display: flex; justify-content: space-between; gap: 4px 18px; text-align: left; flex-wrap: wrap; } .brands .btn span { font-weight: 400; color: var(--soft); }
.sizes li { display: grid; grid-template-columns: minmax(0, 1fr) auto auto auto; gap: 6px 14px; align-items: center; padding: 10px 0; border-bottom: 1px solid var(--line); }
.sizes label { font-size: 14px; color: var(--soft); } .sizes .field { display: block; width: 104px; color: var(--primary-text-color); font-size: 16px; }
.sets label { display: grid; grid-template-columns: minmax(0, 1fr) 150px; gap: 4px 20px; align-items: center; padding: 12px 0; border-bottom: 1px solid var(--line); } .sets .field { width: 100%; } .sets .sub { display: block; font-size: 15px; }

/* Cooking: one step at a time, readable from across the counter */
dialog.cook { width: 100vw; height: 100dvh; max-width: none; max-height: none; border-radius: 0; background: var(--primary-background-color); }
.stove { height: 100%; display: grid; grid-template: "head head" auto "food step" minmax(0, 1fr) "foot foot" auto / minmax(260px, 30%) minmax(0, 1fr); }
.stove header { grid-area: head; display: flex; align-items: center; gap: 16px; padding: calc(12px + env(safe-area-inset-top, 0px)) clamp(16px, 3vw, 40px) 12px; border-bottom: 1px solid var(--line); }
.stove h1 { flex: 1; min-width: 0; font-size: 20px; font-weight: 500; }
.food { grid-area: food; overflow: auto; padding: 18px clamp(16px, 2vw, 32px); border-right: 1px solid var(--line); overscroll-behavior: contain; }
.food h2 { font-size: 18px; font-weight: 500; margin-bottom: 6px; }
.food li { padding: 8px 10px; margin: 0 -10px; font-size: 17px; line-height: 1.35; border-radius: 8px; color: var(--soft); }
.food li.part { font-weight: 500; padding-top: 16px; } .food li.now { color: var(--primary-text-color); background: var(--secondary-background-color); font-weight: 500; }
.now-step { grid-area: step; overflow: auto; padding: clamp(20px, 4vw, 64px); display: grid; align-content: safe center; overscroll-behavior: contain; }
.now-step p { max-width: 34ch; } .now-step .txt { font-size: clamp(26px, 3.4vw, 50px); line-height: 1.32; text-wrap: pretty; } .now-step .sub { font-size: 18px; margin-bottom: 14px; }
.stove footer { grid-area: foot; display: grid; grid-template-columns: 1fr 1.6fr; gap: 12px; padding: 12px clamp(16px, 3vw, 40px) calc(12px + env(safe-area-inset-bottom, 0px)); border-top: 1px solid var(--line); }
dialog.cook .toast { bottom: calc(108px + env(safe-area-inset-bottom, 0px)); }
.stove footer .btn { min-height: 68px; font-size: 20px; }
@media (max-width: 760px) {
  .stove { grid-template: "head" auto "step" minmax(0, 1fr) "food" auto "foot" auto / minmax(0, 1fr); }
  .food { max-height: 34dvh; border-right: 0; border-top: 1px solid var(--line); padding: 10px 16px; } .food:not(.all) li:not(.now) { display: none; } .food:not(.all) h2 { display: none; }
  .now-step { align-content: safe center; padding: 20px 18px; }
  .tally { background: var(--primary-background-color); }
  .sizes li { grid-template-columns: 1fr 1fr; } .sizes li > :first-child { grid-column: 1 / -1; }
  .much .btn { flex: 1 1 140px; min-width: 0; }
}

/* Groceries */
.item .cost { font-variant-numeric: tabular-nums; float: right; padding-left: 12px; font-weight: 500; font-size: 17px; }
.aisles { columns: 3 380px; column-gap: 40px; }
.aisle { break-inside: avoid; margin-bottom: 26px; }
.aisle h2, .sec { font-size: 18px; font-weight: 500; padding-bottom: 6px; border-bottom: 2px solid var(--primary-text-color); }
.item { display: grid; grid-template-columns: 52px 1fr; border-bottom: 1px solid var(--line); break-inside: avoid; }
.tick { width: 52px; min-height: 60px; display: grid; place-items: center; }
.tick::before { content: ""; width: 26px; height: 26px; border: 2px solid var(--soft); border-radius: 7px; }
.tick::before { display: grid; place-items: center; font-size: 18px; line-height: 1; }
.tick[aria-pressed=true]::before { content: "✓"; background: var(--pick); border-color: var(--pick); color: var(--on-pick, #fff); }
.what { padding: 10px 0; min-width: 0; width: 100%; }
.what b { font-weight: 500; font-size: 18px; }
.what span { display: block; }
.what .buy b { font-size: 16px; }
.what .sub { font-size: 15px; }
.detail { grid-column: 2; padding: 0 0 14px; }
.detail li { padding: 4px 0; font-size: 15px; }
.step { display: flex; align-items: center; gap: 10px; margin-top: 10px; flex-wrap: wrap; }
.field { min-height: 48px; width: 110px; padding: 8px 12px; border: 1px solid var(--line); border-radius: 10px; background: var(--card-background-color); }

/* Recipes */
.find { width: min(420px, 100%); flex: 1 1 260px; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }
.book { columns: 4 300px; column-gap: 36px; }
.entry { display: block; width: 100%; padding: 13px 0; border-bottom: 1px solid var(--line); break-inside: avoid; min-height: 64px; }
.entry b { font-weight: 500; font-size: 18px; line-height: 1.25; display: block; }
.entry span { color: var(--soft); font-size: 15px; }
.entry .flag { color: var(--warn); }

/* Adding an ingredient */
.form { border: 1px solid var(--line); border-radius: 12px; padding: 16px; margin-top: 14px; }
.form h3 { font-size: 18px; font-weight: 500; }
.form label { display: block; margin-top: 12px; color: var(--soft); font-size: 15px; }
.form .field { display: block; width: 100%; margin-top: 4px; font-size: 16px; }
.form .pair { display: grid; grid-template-columns: 1fr 1fr; gap: 0 14px; }
.form .check { display: flex; align-items: center; gap: 10px; min-height: 48px; color: inherit; }
.form .check input { width: 24px; height: 24px; accent-color: var(--pick); }
.picks button { display: block; width: 100%; min-height: 48px; padding: 10px 2px; border-bottom: 1px solid var(--line); }

/* Photos */
.photo { float: right; width: min(340px, 42%); aspect-ratio: 4 / 3; object-fit: cover; border-radius: 12px; margin: 0 0 16px 24px; }
.sheet .note, .sheet .form { display: flow-root; }
.sheet .two { clear: right; }
.option b { display: block; font-weight: inherit; }
.option img { display: block; width: 100%; margin: 2px 0 9px; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 8px; background: var(--line); }
.picked { overflow: hidden; }
.picked img { display: block; width: calc(100% + 28px); margin: -14px -14px 12px; aspect-ratio: 16 / 9; object-fit: cover; }
.entry.pic { display: grid; grid-template-columns: minmax(0, 1fr) 72px; gap: 0 14px; align-items: center; }
.entry img { width: 72px; height: 72px; object-fit: cover; border-radius: 10px; }

/* Choices */
.choice { display: flex; flex-wrap: wrap; gap: 8px 10px; align-items: center; margin-top: 10px; }
.choice > span { flex: 1 0 100%; }
.tag { display: inline-block; font-size: 13px; padding: 2px 8px; border: 1px solid var(--line); border-radius: 6px; }

/* Extra shopping */
.extra li { padding: 12px 0; border-bottom: 1px solid var(--line); }

/* The store cart */
.cart li { padding: 10px 0; border-bottom: 1px solid var(--line); }
.cart li b { font-weight: 500; }
.cart li:last-child { border: 0; }

/* Dialog */
dialog { border: 0; padding: 0; width: min(980px, 96vw); max-height: 92dvh; border-radius: 16px; background: var(--card-background-color, #fff); color: var(--primary-text-color); overflow: auto; overscroll-behavior: contain; }
dialog::backdrop { background: rgba(0,0,0,.55); }
.sheet { padding: clamp(18px, 3vw, 32px); }
.sheet header { display: flex; gap: 16px; align-items: flex-start; margin-bottom: 14px; }
.sheet h1 { font-size: clamp(24px, 3vw, 32px); font-weight: 500; line-height: 1.15; flex: 1; text-wrap: balance; }
.sheet h2 { font-size: 20px; font-weight: 500; margin: 24px 0 8px; }
.two { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); gap: 8px 40px; }
.two li { padding: 8px 0; border-bottom: 1px solid var(--line); }
.two li.part, .two ol li.part { font-weight: 500; font-size: 17px; padding: 16px 0 6px; border: 0; counter-increment: none; counter-set: s 0; }
.two li.part:first-child { padding-top: 6px; }
.two ol li.part::before { content: none; }
.two ol { counter-reset: s; } .two ol li { counter-increment: s; border: 0; padding: 8px 0 8px 34px; position: relative; font-size: 18px; line-height: 1.5; }
.two ol li::before { content: counter(s); position: absolute; left: 0; font-weight: 500; color: var(--pick); }
.days { display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px; }
.days .btn { padding: 8px 4px; }
.acts { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; }
.toast { display: flex; align-items: center; gap: 18px; } .toast button { font-weight: 500; text-decoration: underline; text-underline-offset: 3px; min-height: 36px; white-space: nowrap; }
dialog.big { width: min(1240px, 96vw); }
.big .sheet { padding-bottom: 0; } .big .two { margin-bottom: 24px; }
.big .sheet header { position: sticky; top: 0; z-index: 2; background: var(--card-background-color, #fff); margin: calc(-1 * clamp(18px, 3vw, 32px)) calc(-1 * clamp(18px, 3vw, 32px)) 6px; padding: clamp(14px, 2vw, 22px) clamp(18px, 3vw, 32px) 10px; }
@media (max-width: 760px) { .sheet header:has([data-do=pin]) { flex-wrap: wrap; gap: 8px; } .sheet header:has([data-do=pin]) h1 { flex: 1 0 100%; } }
.big .two li { font-size: 18px; }
.foot { position: sticky; bottom: 0; z-index: 2; display: flex; align-items: center; gap: 8px 16px; background: var(--card-background-color, #fff); border-top: 1px solid var(--line); margin: 0 calc(-1 * clamp(18px, 3vw, 32px)); padding: 12px clamp(18px, 3vw, 32px); }
.foot .days { flex: 1; } .foot .btn { min-height: 46px; }
.tonight { border: 1px solid var(--line); border-radius: 12px; padding: 4px 18px 18px; margin: 16px 0 6px; } .tonight h2 { font-size: 18px; margin: 14px 0 4px; } .tonight .acts { margin-top: 8px; }
@media (max-width: 1100px) {
  /* Room beside the name here: the photo goes next to it, so the list stays short. */
  .option { display: flow-root; }
  .option img { float: left; width: 96px; margin: 0 14px 0 0; aspect-ratio: 4 / 3; }
  .week { grid-template-columns: 1fr; border-top: 0; }
  .day { border-right: 0; border-top: 1px solid var(--line); padding: 14px 10px; }
  .picked, .empty { min-height: 0; }
  /* With the days under each other, a strip of them comes up to drop on. */
  #strip.show { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; position: fixed; left: 0; right: 0; bottom: 0; z-index: 25; padding: 10px 8px calc(10px + env(safe-area-inset-bottom, 0px)); background: var(--card-background-color); border-top: 1px solid var(--line); box-shadow: 0 -8px 30px rgba(0,0,0,.35); }
  #strip div { min-height: 76px; border: 2px dashed var(--line); border-radius: 10px; display: grid; place-content: center; text-align: center; font-weight: 500; }
  #strip div span { display: block; font-size: 13px; font-weight: 400; color: var(--soft); }
  #strip div.full { border-style: solid; }
  #strip div.over { background: var(--pick); border-color: var(--pick); color: var(--on-pick, #fff); } #strip div.over span { color: inherit; }
}
@media (max-width: 700px) { .photo { float: none; display: block; width: 100%; margin: 0 0 14px; aspect-ratio: 3 / 2; } .two { grid-template-columns: 1fr; } .days { grid-template-columns: repeat(4, 1fr); } .foot { flex-wrap: wrap; } .foot > span { flex: 1 0 100%; } .foot .days { grid-template-columns: repeat(7, 1fr); gap: 4px; } .foot .days .btn { padding: 6px 0; font-size: 15px; } .top .btn { flex: 1 1 auto; } .top h1 { flex-basis: 100%; } }
`;

/* One live connection per page of the app, shared by the cards and kept per week.
 *
 * A wall screen stays open for months, so this has to outlast restarts: it starts
 * over whenever Home Assistant reconnects, and keeps trying while the integration
 * is still loading. The last view stays on screen meanwhile.
 */
const RETRY = 4000;
const feeds = new Map();
function openFeed(connection, week, key) {
  const feed = { connection, listeners: new Set(), view: null, error: null };
  let run = 0, timer = null, off = null, closed = false;
  const tell = () => feed.listeners.forEach((l) => l());
  const again = () => { clearTimeout(timer); if (!closed) timer = setTimeout(start, RETRY); };
  const drop = () => { off?.().catch(() => {}); off = null; };
  async function start() {
    clearTimeout(timer);
    const mine = ++run;
    drop();
    try {
      const stop = await connection.subscribeMessage(
        (view) => {
          if (mine !== run) return;
          if (view.closed) { again(); return; }
          feed.view = view;
          feed.error = null;
          tell();
        },
        { type: "family_kitchen/subscribe", ...(week ? { week } : {}) },
        { resubscribe: false },
      );
      if (mine === run && !closed) off = stop; else stop().catch(() => {});
    } catch (err) {
      if (mine !== run || closed) return;
      feed.error = err;
      tell();
      again();
    }
  }
  connection.addEventListener("ready", start);
  feed.close = () => {
    closed = true;
    run++;
    clearTimeout(timer);
    connection.removeEventListener("ready", start);
    drop();
    if (feeds.get(key) === feed) feeds.delete(key);
  };
  feeds.set(key, feed);
  start();
  return feed;
}
function follow(hass, week, listener) {
  const key = week || "";
  let feed = feeds.get(key);
  if (!feed || feed.connection !== hass.connection) feed = openFeed(hass.connection, week, key);
  feed.listeners.add(listener);
  return {
    get view() { return feed.view; },
    get error() { return feed.error; },
    stop() {
      feed.listeners.delete(listener);
      if (!feed.listeners.size) feed.close();
    },
  };
}

// Phone photos run to 10 MB and more. This makes one sharp enough for a wall screen, turned the right way up.
const LONGEST = 1600;
async function shrink(file) {
  const picture = await createImageBitmap(file);
  const by = Math.min(1, LONGEST / Math.max(picture.width, picture.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(picture.width * by);
  canvas.height = Math.round(picture.height * by);
  const pen = canvas.getContext("2d");
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.imageSmoothingQuality = "high";
  pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
  picture.close();
  return new Promise((done, fail) => canvas.toBlob((blob) => (blob ? done(blob) : fail(new Error("empty picture"))), "image/jpeg", 0.86));
}

class KitchenCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = `<style>${CSS}</style><div class="page" id="page"></div><dialog aria-labelledby="dt"></dialog><div id="toast" role="status"></div>`;
    this.page = this.shadowRoot.getElementById("page");
    this.dialog = this.shadowRoot.querySelector("dialog");
    this.toaster = this.shadowRoot.getElementById("toast");
    this.week = null;
    this.shadowRoot.addEventListener("click", (e) => this._click(e));
    this.shadowRoot.addEventListener("change", (e) => this._change(e));
    this.shadowRoot.addEventListener("input", (e) => this._input(e));
    this.dialog.addEventListener("close", () => { this.open = null; this.form = null; this._stop(); this.shadowRoot.append(this.toaster); this.dialog.innerHTML = ""; this.dialog.className = ""; });
  }
  setConfig(config) { this.config = config || {}; }
  getCardSize() { return 12; }
  getGridOptions() { return { columns: "full", min_columns: 6 }; }
  static getStubConfig() { return {}; }
  set hass(hass) {
    const first = !this._hass || this._hass.connection !== hass.connection;
    this._hass = hass;
    if (first && this.isConnected) this._follow();
  }
  connectedCallback() {
    window.addEventListener("family-kitchen-pin", this._pinned ||= () => { if (this.view && !this.form) this._draw(); });
    if (this._hass && !this.feed) this._follow();
    // Home Assistant puts a page away once the phone has been locked for five minutes, and puts it back after.
    if (this._away) { this._away = false; if (this.open) this.dialog.showModal(); }
    if (this.cook) this._wake();
  }
  disconnectedCallback() {
    this.feed?.stop(); this.feed = null;
    window.removeEventListener("family-kitchen-pin", this._pinned);
    if (this.dialog.open) { this._away = true; this.dialog.removeAttribute("open"); }
    this._sleep();
  }
  _follow() {
    this.feed?.stop();
    this.feed = follow(this._hass, this.week, () => this._draw());
    this._draw();
  }
  showWeek(week) { this.week = week; this._follow(); }
  _ink() {
    // Themes can set a pale main color with white text on it. Use whichever of black and white reads better.
    const probe = document.createElement("i");
    probe.style.cssText = "display:none;color:var(--primary-color)";
    this.shadowRoot.append(probe);
    const rgb = (getComputedStyle(probe).color.match(/[\d.]+/g) || []).slice(0, 3).map(Number);
    probe.remove();
    if (rgb.length < 3) return;
    const [r, g, b] = rgb.map((v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    const light = 0.2126 * r + 0.7152 * g + 0.0722 * b;
    this.style.setProperty("--on-pick", 1.05 / (light + 0.05) >= 4.5 ? "#fff" : "#000");
  }
  _draw() {
    if (!this.feed) return;
    this._ink();
    this.view = this.feed.view;
    if (this.feed.error && !this.view) { this.page.innerHTML = `<div class="note"><h2>Waiting for Family Kitchen</h2><p>This page fills in by itself once Home Assistant has started. If it stays like this, check Family Kitchen under Settings, Devices &amp; services.</p></div>`; return; }
    if (!this.view) { this.page.innerHTML = `<p class="sub">Loading…</p>`; return; }
    if (!this.view.recipes.length) { this.page.innerHTML = this._nothing(); return; }
    this.draw();
    this._back();
    // Someone filling in a form keeps it, whatever changes on another screen.
    if (this.open && !this.form) this._refresh();
  }
  _nothing() {
    return `<div class="top"><h1>No recipes here yet</h1></div>${this.view.admin
      ? `<p style="margin-bottom:14px">Load the file with your recipes, ingredients and dinners to begin.</p><button class="btn go" data-do="pickfile">Choose the file</button><input type="file" accept=".json,application/json" hidden data-file>`
      : `<p>Someone with an administrator login needs to load the recipes first.</p>`}`;
  }
  async call(type, data = {}) {
    try { return { ok: true, result: await this._hass.connection.sendMessagePromise({ type: "family_kitchen/" + type, ...data }) }; }
    catch (err) { this.toast(err?.message || "That didn't work. Try again."); return { ok: false }; }
  }
  toast(text, act) {
    const t = this.toaster;
    t.innerHTML = `<div class="toast">${esc(text)}</div>`;
    if (act) {
      const b = document.createElement("button");
      b.textContent = act.label;
      b.addEventListener("click", (e) => { e.stopPropagation(); t.innerHTML = ""; act.run(); });
      t.firstElementChild.append(b);
    }
    // A dialog sits above everything else on the page, so the message has to go inside it.
    if (this.dialog.open) this.dialog.append(t); else this.shadowRoot.append(t);
    clearTimeout(this._t);
    this._t = setTimeout(() => { t.innerHTML = ""; this.shadowRoot.append(t); }, act ? 9000 : 5000);
  }
  async _undo(undo) { const { ok } = await this.call("undo", { undo }); if (ok) this.toast("Changed back."); }
  _click(e) {
    if (e.target === this.dialog) { this.dialog.close(); return; }
    const el = e.target.closest("[data-do]");
    if (!el || el.disabled) return;
    const run = this["do_" + el.dataset.do];
    if (run) run.call(this, el.dataset, el);
  }
  _change(e) {
    const el = e.target;
    if (el.matches("[data-file]")) this._load(el);
    else if (el.matches("[data-photo]")) { const file = el.files[0]; el.value = ""; if (file) this.addPhoto(el.dataset.photo, file); }
    else if (el.dataset.set) this["set_" + el.dataset.set]?.call(this, el.dataset, el.value.trim(), el);
  }
  async do_save() {
    const { ok, result } = await this.call("export");
    if (!ok) return;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(result, null, 1)], { type: "application/json" }));
    a.download = `family-kitchen-${this.view.today}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }
  do_pickfile() { this.shadowRoot.querySelector("[data-file]").click(); }
  async _load(input) {
    const file = input.files[0];
    if (!file) return;
    let data;
    try { data = JSON.parse(await file.text()); } catch { this.toast("That file couldn't be read."); return; }
    const { ok, result } = await this.call("import", { file: data });
    input.value = "";
    if (ok && result.text) this.toast(`Added steps and ingredients to ${count(result.text, "recipe")}.`);
    else if (ok) this.toast(`Loaded ${count(result.recipes, "recipe")} and ${count(result.ingredients, "ingredient")}.`);
  }

  /* What a dinner's choices come to: the meat always, the rest only when it isn't the usual one. */
  _buying(m, option) {
    const said = m.choices.filter((c) => c.group === "Meat" || c.picked || c.options[0].share === null).map((c) => {
      const buy = c.options.filter((o) => o.share).map((o) => o.name.toLowerCase());
      if (option && !c.picked) return c.options.map((o) => o.name.toLowerCase()).join(" or ");
      return !buy.length ? `choose the ${c.group.toLowerCase()}` : buy.length === 2 ? `half ${buy[0]}, half ${buy[1]}` : buy.join(", ");
    });
    const text = said.join(", ");
    return esc(text.charAt(0).toUpperCase() + text.slice(1));
  }
  _choose(m) {
    const row = (c) => {
      const buy = c.options.filter((o) => o.share).map((o) => o.name);
      const set = (label, options) => `<button class="btn ${buy.length === options.length && options.every((o) => buy.includes(o)) ? "on" : ""}" data-do="pickone" data-id="${m.id}" data-group="${esc(c.group)}" data-options="${esc(JSON.stringify(options))}">${esc(label)}</button>`;
      const names = c.options.map((o) => o.name), both = names.length === 2 ? names : ["Beef", "Venison"].every((n) => names.includes(n)) ? ["Beef", "Venison"] : null;
      return `<div class="choice"><span class="sub">${esc(c.group)}</span>${c.options.map((o) => set(o.usual ? `${o.name} (usual)` : o.name, [o.name])).join("")}${both ? set("Half and half", both) : ""}</div>`;
    };
    return m.choices.map(row).join("");
  }
  /* Photos live in Home Assistant's own picture storage. The recipe only keeps which one is its own. */
  _img(photo, size, cls = "") {
    if (!photo) return "";
    const path = `/api/image/serve/${encodeURIComponent(photo)}/${size}`;
    return `<img ${cls ? `class="${cls}"` : ""} src="${esc(this._hass.hassUrl ? this._hass.hassUrl(path) : path)}" alt="" loading="lazy" decoding="async">`;
  }
  do_pickphoto() { this.dialog.querySelector("[data-photo]").click(); }
  do_nophoto({ id }) { this.call("set_photo", { recipe: id, photo: null }); }
  async addPhoto(id, file) {
    let small;
    this.toast("Adding the photo…");
    try { small = await shrink(file); } catch { this.toast("That picture couldn't be opened. Try a JPEG or PNG."); return false; }
    try {
      const form = new FormData();
      form.append("file", new File([small], `family-kitchen-${id}.jpg`, { type: "image/jpeg" }));
      const answer = await this._hass.fetchWithAuth("/api/image/upload", { method: "POST", body: form });
      if (!answer.ok) throw new Error(answer.status);
      const { ok } = await this.call("set_photo", { recipe: id, photo: (await answer.json()).id });
      if (ok) this.toast("Photo added.");
      return ok;
    } catch { this.toast("The photo didn't upload. Check the connection and try again."); return false; }
  }

  /* Dialogs. this.open is a function that draws the current one, so a change redraws it in place. */
  async show(draw) {
    this.open = draw;
    await this._refresh();
    if (this.open === draw && !this.dialog.open) this.dialog.showModal();
  }
  async _refresh() {
    const draw = this.open;
    const html = await draw();
    if (this.open !== draw) return;
    if (!html) { this.dialog.close(); return; }
    const at = this.dialog.scrollTop;
    const telling = this.toaster.parentNode === this.dialog;
    this.dialog.innerHTML = html;
    if (telling) this.dialog.append(this.toaster);
    this.dialog.scrollTop = at;
  }
  do_close() { this.open = null; if (this.cook) this._stop(); this.dialog.close(); }

  do_recipe({ id }) { this.form = null; this.edit = false; this.show(() => this._recipe(id)); }
  do_wholerecipe({ id }) {
    this.dialog.close();
    history.pushState(null, "", `/family_kitchen/recipes/${id}`);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }
  /* Pinned, a recipe is what this phone goes back to, and its screen stays on. */
  _pin(recipe, name, meal, small = "small") {
    if (!this._hass.panels?.family_kitchen) return "";
    const on = pin.is(recipe, meal);
    return `<button class="btn ${small} ${on ? "on" : ""}" aria-pressed="${on}" data-do="pin" data-key="pin" data-id="${recipe}" data-name="${esc(name)}" data-meal="${meal || ""}">${on ? "Pinned" : "Pin"}</button>`;
  }
  async do_pin({ id, name, meal }) {
    if (pin.is(id, meal)) { this.do_unpinned(); return; }
    const state = await pin.set({ recipe: id, name, ...(meal ? { meal, week: this.view.week } : {}), ...(this.cook ? { cook: this._cooking() } : {}) });
    this.toast(state === null ? "This browser doesn't keep anything, so it can't be pinned here." : `Pinned. Home Assistant opens here again on this device${state === "on" ? ", and the screen stays on" : state === "touch" ? ". Tap once more to keep the screen on" : ". This browser can't keep the screen on"}.`);
  }
  do_unpinned() { pin.clear(); this.toast("Unpinned."); }
  /* After a start that went back to the pin: open what was open. */
  _back() {}
  _recook(p) { if (p.cook) this.do_cook({ id: p.recipe, batches: p.cook.batches, meal: p.cook.meal, from: p.meal || "" }, null, p.cook.at); }
  do_edit() { this.edit = !this.edit; this.form = null; this._refresh(); }

  /* Adding an ingredient: find it, or describe a new one. */
  async do_addline({ id, text, name, ingredient, unit, qty }) {
    const [{ ok, result }, { ok: found, result: recipe }] = await Promise.all([this.call("ingredients"), this.call("recipe", { recipe: id })]);
    if (!ok || !found) return;
    this.items = result;
    this.form = { recipe: id, wording: text || "", name: name || "", ingredient: ingredient || null, unit: unit || "count", qty: qty || "", isnew: false, category: "Spices & baking", size: "", package: "", staple: false, instead: "", lines: recipe.lines.map((l, at) => ({ at, name: l.name, ingredient: l.ingredient })) };
    await this._refresh();
    this.dialog.querySelector(".form")?.scrollIntoView({ block: "nearest" });
    this.dialog.querySelector(`[data-f="${this.form.ingredient ? "qty" : "name"}"]`)?.focus();
  }
  _input(e) {
    const f = e.target.dataset?.f;
    if (!f || !this.form) return;
    this.form[f] = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    if (f === "name") this.dialog.querySelector(".picks").innerHTML = this._picks();
    if (f === "unit") this.dialog.querySelectorAll("[data-unit]").forEach((x) => { x.textContent = this._unit(); });
  }
  do_reviewok({ id }) { this.call("review", { recipe: id, action: "ok" }); }
  async do_reviewundo({ id, gone }) {
    const { ok } = await this.call("review", { recipe: id, action: "undo" });
    if (!ok) return;
    if (gone) this.dialog.close();
    this.toast(gone ? "Recipe removed." : "The old version is back.");
  }
  _review(id, v) {
    const when = new Date(v.at).toLocaleDateString(undefined, { month: "short", day: "numeric" });
    return `<div class="note" style="margin:16px 0 0"><h2>${esc(v.by)} ${v.new ? "added" : "changed"} this on ${when}</h2>${v.new && !v.what.length ? `<p>Compare it with the original before you cook or shop from it.</p>` : `<ul>${v.what.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>`}
      <div class="acts" style="margin-top:0"><button class="btn small" data-do="reviewok" data-id="${id}">Looks right</button><button class="btn small" data-do="reviewundo" data-id="${id}" data-gone="${v.new ? "1" : ""}">${v.new ? "Remove this recipe" : "Undo the changes"}</button></div></div>`;
  }
  _unit() { return this.form.unit === "count" ? "" : `, in ${this.form.unit}`; }
  _picks() {
    const typed = this.form.name.trim(), words = typed.toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return "";
    const hits = this.items.filter((i) => words.every((w) => i.name.toLowerCase().includes(w)));
    const some = hits.length ? hits : this.items.filter((i) => words.some((w) => w.length > 3 && i.name.toLowerCase().includes(w)));
    const list = some.slice(0, 5).map((i) => `<button data-do="pickitem" data-id="${i.id}">${esc(i.name)} <span class="sub">${esc(i.package || "")}</span></button>`).join("");
    const fresh = this.items.some((i) => i.name.toLowerCase() === typed.toLowerCase()) ? "" : `<button data-do="newitem">Add “${esc(typed)}” as a new ingredient</button>`;
    return hits.length ? list + fresh : fresh + list;
  }
  do_pickitem({ id }) { const i = this.items.find((x) => x.id === id); Object.assign(this.form, { ingredient: id, name: i.name, qty: i.unit === this.form.unit ? this.form.qty : "", unit: i.unit, isnew: false }); this._refresh(); }
  do_newitem() { this.form.isnew = true; this.form.name = this.form.name.trim(); this._refresh(); }
  do_otheritem() { Object.assign(this.form, { ingredient: null, isnew: false }); this._refresh(); }
  do_cancelform() { this.form = null; this._refresh(); }
  async do_saveline() {
    const f = this.form, qty = Number(f.qty), size = Number(f.size);
    if (!(qty > 0)) { this.toast("Fill in how much the recipe uses."); return; }
    if (f.isnew && !(size > 0)) { this.toast("Fill in how much one package holds."); return; }
    const { ok } = await this.call("add_line", { recipe: f.recipe, qty, wording: f.wording,
      ...(f.instead ? { instead_of: { line: Number(f.instead), ingredient: f.lines[Number(f.instead)].ingredient } } : {}),
      ...(f.isnew ? { new: { name: f.name, category: f.category, unit: f.unit, package_size: size, package: f.package, staple: f.staple } } : { ingredient: f.ingredient }) });
    if (ok) { this.form = null; await this._refresh(); this.toast(`${f.name} will be on the list when you plan this.`); }
  }
  do_usualone({ id, line, ingredient }) { this.call("make_usual", { recipe: id, line: Number(line), ingredient }); }
  do_removeline({ id, line, ingredient }) { this.call("remove_line", { recipe: id, line: Number(line), ingredient: ingredient || null }); }
  do_ignore({ id, text }) { this.call("ignore_missing", { recipe: id, wording: text }); }
  _form() {
    const f = this.form, ready = f.ingredient || f.isnew;
    const versions = (f.lines || []).filter((l) => l.ingredient && l.ingredient !== f.ingredient);
    const field = (k, label, extra = "", unit = false) => `<label>${label}${unit ? `<span data-unit>${esc(this._unit())}</span>` : ""}<input class="field" data-f="${k}" value="${esc(f[k])}" ${extra}></label>`;
    const number = 'type="number" inputmode="decimal" min="0" step="any"';
    const choose = (k, label, options) => `<label>${label}<select class="field" data-f="${k}">${options.map(([v, t]) => `<option value="${esc(v)}" ${f[k] === v ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>`;
    return `<div class="form"><h3>${ready ? `Add ${esc(f.name)}` : "Which ingredient is it?"}</h3>${f.wording ? `<p class="sub">The recipe says “${esc(f.wording)}”</p>` : ""}
      ${ready ? `<button class="linkish" data-do="otheritem">Choose a different ingredient</button>` : `${field("name", "Search, or type a new name", 'autocomplete="off"')}<div class="picks">${this._picks()}</div>`}
      ${f.isnew ? `<div class="pair">${choose("unit", "Measured in", UNIT_NAMES)}${choose("category", "Aisle", AISLES.map((a) => [a, a]))}</div>` : ""}
      ${ready ? field("qty", "The recipe uses", number, true) : ""}
      ${ready && versions.length ? choose("instead", "Is it another version of something?", [["", "No, the recipe needs it as well"], ...versions.map((l) => [`${l.at}`, `Yes, use it instead of ${l.name}`])]) : ""}
      ${f.isnew ? `<div class="pair">${field("size", "One package holds", number, true)}${field("package", "What to pick up", 'placeholder="0.6 oz jar"')}</div><label class="check"><input type="checkbox" data-f="staple" ${f.staple ? "checked" : ""}>We always keep this in the house</label>` : ""}
      <div class="acts">${ready ? `<button class="btn go" data-do="saveline">Add it</button>` : ""}<button class="btn" data-do="cancelform">Cancel</button></div></div>`;
  }
  async do_plan({ id, day }) {
    const { ok } = await this.call("add_meal", { recipe: id, week: this.view.week, day });
    if (ok) { this.dialog.close(); this.toast(`Planned for ${LONG[day]}.`); }
  }
  async do_extraadd({ id }) {
    const { ok } = await this.call("extra_add", { recipe: id });
    if (ok) { this.dialog.close(); this.toast("Added. It's on Groceries, under Extra shopping."); }
  }
  async set_servings_of({ id }, value) { if (value) await this.call("edit_recipe", { recipe: id, changes: { servings: Number(value) } }); }
  do_batch({ id, value }) { this.call("edit_recipe", { recipe: id, changes: { batch: value } }); }
  do_tier({ id, value }) { this.call("edit_recipe", { recipe: id, changes: { tier: value } }); }
  set_line({ id, line, ingredient }, value) { if (value) this.call("edit_line", { recipe: id, line: Number(line), ingredient: ingredient || null, qty: Number(value) }); }
  do_lineok({ id, line, ingredient }) { this.call("edit_line", { recipe: id, line: Number(line), ingredient: ingredient || null, checked: true }); }

  /* `plan` is for a recipe that was opened from the week: what goes above it, and under it. */
  async _recipe(id, plan) {
    const { ok, result: r } = await this.call("recipe", { recipe: id, ...(plan?.batches ? { batches: plan.batches } : {}) });
    if (!ok) return null;
    const facts = [r.effort && `${r.effort} effort`, !/^not listed/i.test(r.total_time || "") && r.total_time, r.servings ? `Serves ${num(r.servings)}` : null].filter(Boolean).join(", ");
    const n = r.nutrition || {};
    const flagged = new Map(r.warnings.map((w) => [w.line, w.text]));
    const lines = r.lines.map((l, i) => `<li>${esc(l.as_written || l.name)}${flagged.has(i) ? `<p class="sub">${esc(flagged.get(i))} <button class="linkish" data-do="lineok" data-id="${id}" data-line="${i}" data-ingredient="${l.ingredient || ""}">It's right</button></p>` : ""}${this.edit
      ? `<div class="step"><label class="sub" for="q${i}">Shop for</label><input class="field" id="q${i}" type="number" inputmode="decimal" min="0" step="any" value="${l.qty ?? ""}" data-set="line" data-id="${id}" data-line="${i}" data-ingredient="${l.ingredient || ""}"><span class="sub">${esc(l.unit === "count" ? "" : l.unit)} ${esc(l.name)}</span><button class="linkish" data-do="removeline" data-id="${id}" data-line="${i}" data-ingredient="${l.ingredient || ""}" aria-label="Take ${esc(l.name)} off">Take off</button></div>${l.choice ? `<div class="step"><span class="tag">${esc(l.choice)}</span>${l.usual ? `<span class="sub">Bought unless you pick another</span>` : `<button class="linkish" data-do="usualone" data-id="${id}" data-line="${i}" data-ingredient="${l.ingredient}">Make this the usual one</button>`}</div>` : ""}` : ""}</li>`).join("");
    const url = link(r.source_link), notion = link(r.notion_url);
    return `<div class="sheet"><header><h1 id="dt">${esc(r.name)}</h1>${r.steps.length ? `<button class="btn small go" data-do="cook" data-id="${id}" data-batches="${plan?.batches || 1}" data-meal="${plan?.meal || ""}" data-from="${plan?.id || ""}">Cook it</button>` : ""}${this._pin(id, r.name, plan?.id)}<button class="btn small" data-do="close">Close</button></header>
      ${this._img(r.photo, "original", "photo")}<p class="sub">${esc(facts)}</p>${r.cost ? `<p class="sub">${esc(this._costs(r, plan?.batches))}</p>` : ""}
      ${r.about ? `<p style="margin-top:8px;max-width:70ch">${esc(r.about)}</p>` : ""}
      ${r.history?.cooked ? `<p class="sub">Cooked ${count(r.history.cooked, "time")}${Object.entries(r.history.ratings).map(([k, v]) => `, “${esc(k)}” ${v > 1 ? v + " times" : ""}`).join("")}</p>` : ""}
      ${r.review ? this._review(id, r.review) : ""}
      ${r.servings ? "" : `<div class="note warn" style="margin:16px 0 0"><h2>How many does this serve?</h2><p>Its ingredients can't go on the shopping list until this is filled in.</p><div class="step"><input class="field" type="number" inputmode="decimal" min="0" step="any" aria-label="Servings" data-set="servings_of" data-id="${id}"><button class="btn">Save</button></div></div>`}
      ${r.missing.length ? `<div class="note warn" style="margin:16px 0 0"><h2>${count(r.missing.length, "ingredient")} won't be bought</h2><p>The recipe lists ${r.missing.length === 1 ? "it" : "them"}, but the shopping list doesn't know about ${r.missing.length === 1 ? "it" : "them"} yet.</p><ul>${r.missing.map((m) => `<li class="step"><span style="flex:1 1 220px">${esc(m.text)}</span><button class="btn small" data-do="addline" data-id="${id}" data-text="${esc(m.text)}" data-name="${esc(m.name)}" data-ingredient="${m.ingredient || ""}" data-unit="${esc(m.unit)}" data-qty="${m.qty ?? ""}">Add it</button><button class="btn small" data-do="ignore" data-id="${id}" data-text="${esc(m.text)}">Not needed</button></li>`).join("")}</ul></div>` : ""}
      ${this.form && !this.edit ? this._form() : ""}
      ${plan ? plan.above : ""}
      ${r.choices.length && !plan?.above ? `<div class="note" style="margin:16px 0 0"><h2>You can choose</h2><ul>${r.choices.map((c) => `<li>${esc(c.group)}: ${esc(c.options.map((o) => o.name + (o.usual ? " (usual)" : "")).join(", "))}</li>`).join("")}</ul><p class="sub">${plan ? "Put it on a day, then open it there to choose." : "Plan it, then tap the dinner to pick."}</p></div>` : ""}
      ${plan ? "" : `<h2>Cook it in the week of ${shortDate(this.view.week)}</h2>
      <div class="days">${DAYS.map((d) => `<button class="btn" data-do="plan" data-id="${id}" data-day="${d}" aria-label="${LONG[d]}">${d}</button>`).join("")}</div>
      <button class="linkish" data-do="extraadd" data-id="${id}">Or shop for it outside the week's plan</button>`}
      <div class="two"><section><h2>${this.edit ? "Shopping amounts" : r.scaled ? `Ingredients, ${this._times(r.batches)}` : "Ingredients"}</h2><ul>${(!this.edit && r.written?.length ? r.written.map((text, i) => (r.scaled?.[i] && r.scaled[i] !== text ? `<li>${esc(r.scaled[i])}<span class="was">The recipe says ${esc(text)}</span></li>` : part(text))).join("") + (flagged.size ? `<li class="sub">${count(flagged.size, "shopping amount")} to check. Tap Edit amounts.</li>` : "") : lines) || `<li class="sub">None listed.</li>`}</ul>${this.edit ? (this.form ? this._form() : `<button class="btn" style="margin-top:14px" data-do="addline" data-id="${id}">Add an ingredient</button>`) : ""}</section>
      <section><h2>Steps</h2>${r.scaled && r.steps.length ? `<p class="sub">Amounts and pan sizes in the steps are still for the whole recipe.</p>` : ""}${r.steps.length ? `<ol>${r.steps.map(part).join("")}</ol>` : `<p class="sub">The steps haven't been copied over yet.${notion ? ` <a class="linkish" href="${esc(notion)}" target="_blank" rel="noopener noreferrer">Read them in Notion</a>` : ""}</p>`}
      ${r.notes.length ? `<h2>Notes</h2><ul>${r.notes.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>` : ""}
      ${r.pairs_with ? `<h2>Goes well with</h2><p>${esc(r.pairs_with)}</p>` : ""}
      ${n.calories ? `<h2>Per serving</h2><p>${[`${num(n.calories)} calories`, n.protein && `${num(n.protein)} g protein`, n.carbs && `${num(n.carbs)} g carbs`, n.fat && `${num(n.fat)} g fat`].filter(Boolean).join(", ")}</p>` : ""}
      ${r.source ? `<h2>From</h2><p>${url ? `<a class="linkish" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(r.source)}</a>` : esc(r.source)}</p>` : ""}</section></div>
      ${this.edit ? `<h2>How much to make</h2><div class="acts"><button class="btn ${r.batch === "Scale to us" ? "" : "on"}" data-do="batch" data-id="${id}" data-value="Whole recipe">The whole recipe</button><button class="btn ${r.batch === "Scale to us" ? "on" : ""}" data-do="batch" data-id="${id}" data-value="Scale to us">Just enough for us</button></div>
      <div class="step"><label for="sv">Recipe serves</label><input class="field" id="sv" type="number" inputmode="decimal" min="0" step="any" value="${r.servings ?? ""}" data-set="servings_of" data-id="${id}"></div>
      <h2>List</h2><div class="acts">${TIERS.map((t) => `<button class="btn ${r.tier === t ? "on" : ""}" data-do="tier" data-id="${id}" data-value="${t}">${t}</button>`).join("")}</div>` : ""}
      ${plan ? this._hass.panels?.family_kitchen ? `<p style="margin:0 0 20px"><button class="linkish" data-do="wholerecipe" data-id="${id}">Edit this recipe</button></p>` : "" : `<div class="acts"><button class="btn" data-do="edit">${this.edit ? "Done editing" : "Edit amounts"}</button>${this._hass.panels?.family_kitchen ? `<button class="btn" data-do="wholerecipe" data-id="${id}">Edit everything</button>` : ""}${r.photo && !this.edit ? "" : `<button class="btn" data-do="pickphoto">${r.photo ? "Change the photo" : "Add a photo"}</button><input type="file" accept="image/*" hidden data-photo="${id}">`}${r.photo && this.edit ? `<button class="btn" data-do="nophoto" data-id="${id}">Remove the photo</button>` : ""}</div>`}${plan ? plan.under : ""}</div>`;
  }

  _times(by) { return by === 0.5 ? "for half the recipe" : by === 2 ? "for twice the recipe" : by === 1 ? "for the whole recipe" : `for ${num(by)} times the recipe`; }
  /* What the food in a recipe costs, by the amounts it uses. */
  _costs(r, batches = 1) {
    const c = r.cost, serves = r.servings * (batches || 1), gone = c.unpriced.length;
    return `The food costs about ${dollars(c.total)}${serves ? `, ${dollars(c.total / serves)} a serving` : ""}${gone ? `, without ${gone > 2 ? `${gone} things that have no price yet` : c.unpriced.join(" and ")}` : ""}.`;
  }

  /* Cooking: full screen, one step at a time, and the screen stays on. */
  async do_cook({ id, batches, meal, from }, _, at = 0) {
    const { ok, result: r } = await this.call("recipe", { recipe: id, batches: Number(batches) || 1 });
    if (!ok) return;
    let head = null;
    const steps = [];
    for (const text of r.steps) if (text.startsWith("# ")) head = text.slice(2); else steps.push({ text, head });
    if (!steps.length) { this.toast("This recipe has no steps yet."); return; }
    this.cook = { r, steps, meal, from, at: Math.min(at, steps.length - 1), all: false };
    this._step();
    this.form = null;
    this.dialog.className = "cook";
    this._wake();
    this.show(() => this._stove());
  }
  /* The ingredients a step names, by the last word of their name: “Cheddar, shredded” is cheddar. */
  _named(step) {
    const { r } = this.cook, low = step.toLowerCase(), one = (w) => w.replace(/(ch|sh|ss|x|o)es$/, "$1").replace(/ies$/, "y").replace(/([^s])s$/, "$1");
    const has = (words) => new RegExp(`\\b${words.replace(/[^\p{L}\p{N} ]/gu, ".")}(e?s)?\\b`, "u").test(low);
    return new Set(r.rows.map((row, i) => (!row.heading && row.lines.some((at) => {
      const words = (r.lines[at].name || "").toLowerCase().split(/[,(]/)[0].trim().split(/\s+/), last = words.at(-1), all = [...words.slice(0, -1), one(last)].join(" ");
      // “Pepper” in a step is the spice, not the bell peppers.
      return last && (has(all) || (words.length > 1 && one(last) !== last ? new RegExp(`\\b${last.replace(/[^\p{L}]/gu, ".")}\\b`, "u").test(low) : has(one(last))));
    }) ? i : -1)).filter((i) => i >= 0));
  }
  _stove() {
    const { r, steps, at, all, meal, from } = this.cook, step = steps[at], now = this._named(step.text), last = at === steps.length - 1;
    const line = (row, i) => (row.heading ? `<li class="part">${esc(row.text.slice(2))}</li>` : `<li class="${now.has(i) ? "now" : ""}">${esc(r.scaled?.[i] || row.text)}</li>`);
    return `<div class="stove"><header><h1 id="dt">${esc(r.name)}${r.batches === 1 ? "" : `<span class="sub" style="display:block;font-weight:400;font-size:16px">Ingredients ${this._times(r.batches)}. The steps are written for the whole one.</span>`}</h1>${this._pin(r.id, r.name, from)}<button class="btn small" data-do="close">Stop cooking</button></header>
      <div class="food ${all ? "all" : ""}"><h2>Ingredients</h2><ul>${r.rows.map(line).join("")}</ul></div>
      <div class="now-step" aria-live="polite"><p class="sub">${step.head ? `${esc(step.head)}, step` : "Step"} ${at + 1} of ${steps.length}</p><p class="txt">${esc(step.text)}</p>${this._small() ? `<button class="linkish" style="justify-self:start;margin-top:12px" data-do="allfood">${all ? "Only what this step names" : "All the ingredients"}</button>` : ""}</div>
      <footer><button class="btn" data-do="step" data-by="-1" ${at ? "" : "disabled"}>Back</button>${last ? (meal ? `<button class="btn go" data-do="cookdone">We cooked it</button>` : `<button class="btn go" data-do="close">Done</button>`) : `<button class="btn go" data-do="step" data-by="1">Next step</button>`}</footer></div>`;
  }
  _small() { return innerWidth <= 760; }
  async do_step({ by }) {
    const c = this.cook, to = c.at + Number(by);
    if (to < 0 || to >= c.steps.length) return;
    c.at = to;
    this._step();
    await this._refresh();
    for (const x of this.dialog.querySelectorAll(".now-step")) x.scrollTop = 0;
    this.dialog.querySelector(".food .now")?.scrollIntoView({ block: "nearest" });
    this.dialog.querySelector(`[data-do="step"][data-by="${by}"]:not(:disabled), footer .go`)?.focus({ preventScroll: true });
  }
  /* The pin remembers the step too. */
  _cooking() { const c = this.cook; return { at: c.at, batches: c.r.batches || 1, meal: c.meal || "" }; }
  _step() { if (pin.is(this.cook.r.id, this.cook.from)) pin.change({ cook: this._cooking() }); }
  _stop() { const c = this.cook; if (c && pin.is(c.r.id, c.from)) pin.change({ cook: null }); this.cook = null; this._sleep(); }
  _done(meal) { if (pin.get()?.meal === meal) pin.clear(); }
  do_allfood() { this.cook.all = !this.cook.all; this._refresh(); }
  async do_cookdone() {
    const id = this.cook.meal, { ok } = await this.call("meal", { meal: id, action: "cooked", value: true });
    if (!ok) return;
    this.open = null;
    this._stop();
    this._done(id);
    this.dialog.className = "";
    this.show(() => { const m = this.view.meals.find((x) => x.id === id); return m && `<div class="sheet"><h1 id="dt">How was it?</h1><p class="sub" style="margin:8px 0 6px">${esc(m.title)}</p><div class="acts">${RATINGS.map((x) => `<button class="btn ${m.rating === x ? "on" : ""}" data-do="ratecook" data-id="${id}" data-value="${x}">${x}</button>`).join("")}<button class="btn" data-do="close">Not now</button></div></div>`; });
  }
  async do_ratecook({ id, value }) { const { ok } = await this.call("meal", { meal: id, action: "rate", value }); if (ok) this.dialog.close(); }
  _wake() {
    this._turn ||= (e) => { if (this.cook && this.dialog.open && (e.key === "ArrowRight" || e.key === "ArrowLeft")) { e.preventDefault(); this.do_step({ by: e.key === "ArrowRight" ? 1 : -1 }); } };
    window.addEventListener("keydown", this._turn);
    return screenOn.hold(this);
  }
  _sleep() { screenOn.release(this); if (this._turn) window.removeEventListener("keydown", this._turn); }

  /* What the store sells of one ingredient: its brand, and the sizes and prices on file. */
  do_store({ id }) { this.form = null; this.dialog.className = ""; this.show(() => this._store(id)); }
  async _store(id) {
    const { ok, result } = await this.call("pantry");
    const x = ok && result.find((i) => i.id === id);
    if (!x) return null;
    const own = this.view.settings.brand, low = (t) => t.toLowerCase(), unit = x.unit === "count" ? "each" : x.unit;
    const each = (v) => (v < 0.1 ? `${num(v * 100)}¢` : dollars(v));
    const brands = [...(x.brands.some((b) => low(b.brand) === low(own)) ? [] : [{ brand: own, sizes: [], per_unit: null }]), ...x.brands, ...(x.brands.some((b) => low(b.brand) === low(x.buys)) || low(x.buys) === low(own) ? [] : [{ brand: x.buys, sizes: [], per_unit: null }])];
    brands.sort((a, b) => (low(b.brand) === low(own)) - (low(a.brand) === low(own)));
    const loose = (b) => low(b.brand) === "no brand" && low(x.buys) === low(own);
    const others = brands.some((b) => low(b.brand) !== low(own) && low(b.brand) !== "no brand" && b.sizes.length), wanted = x.brand_to_choose;
    const row = (b) => { const on = low(b.brand) === low(x.buys); return `<button class="btn ${on ? "on" : ""}" aria-pressed="${on}" data-do="brand" data-id="${id}" data-brand="${esc(b.brand)}"><b style="font-weight:500">${esc(b.brand)}</b><span>${b.per_unit ? `${each(b.per_unit)} ${unit === "each" ? "each" : `per ${unit}`}, ` : ""}${b.sizes.length ? count(b.sizes.length, "size") : "no sizes on file"}${loose(b) ? `, bought along with ${esc(own)}` : ""}</span></button>`; };
    const sizes = (x.sizes || []).filter((z) => !z.gone).sort((a, b) => (low(b.brand) === low(x.buys)) - (low(a.brand) === low(x.buys)) || a.brand.localeCompare(b.brand) || (a.holds || 0) - (b.holds || 0));
    const field = (z, k, label, value) => `<label>${label}<input class="field" type="number" inputmode="decimal" min="0" step="any" value="${value ?? ""}" data-set="storesize" data-id="${id}" data-size="${z.id}" data-k="${k}"></label>`;
    return `<div class="sheet"><header><h1 id="dt">${esc(x.name)}</h1><button class="btn small" data-do="close">Close</button></header>
      ${x.pinned ? `<div class="note"><p>You set this size yourself: ${esc(x.package)}. Prices and sizes from the store aren't used while it's set.</p><button class="btn small" data-do="unpin" data-id="${id}">Use what the store sells</button></div>` : ""}
      <h2 style="margin-top:6px">Brand to buy</h2>
      ${wanted && others ? `<p>These are the brands Duet found. Choose one and it's bought from now on.</p>` : ""}
      <div class="brands">${brands.map(row).join("")}
      ${wanted && !others ? `<div class="note" style="margin:0"><p>Duet will look for name brands the next time it looks up prices. They show up here to choose from.</p><button class="btn small" data-do="brand" data-id="${id}" data-brand="${esc(x.buys)}">Never mind</button></div>` : `<button class="btn" data-do="wantbrands" data-id="${id}"><b style="font-weight:500">${others ? "Look for more name brands" : "Brand name"}</b><span>Duet finds which ones there are</span></button>`}</div>
      <div class="step"><input class="field" style="width:220px" maxlength="60" placeholder="Or type a brand" aria-label="Type a brand" data-set="ownbrand" data-id="${id}"></div>
      <h2>Sizes on file</h2>${sizes.length ? `<ul class="sizes">${sizes.map((z) => `<li><div><b style="font-weight:500">${esc(z.product)}</b><p class="sub">${esc(z.brand)}, ${esc(z.size)}${z.by_weight ? `, ${dollars(z.price)} per lb` : ""}. Looked up ${shortDate(z.at)}${z.available === false ? ", sold out" : ""}${z.sale_price ? `. On sale for ${dollars(z.sale_price)}${z.coupon ? " with a coupon" : ""}${z.sale_ends ? ` until ${esc(z.sale_ends)}` : ""}` : ""}</p>${z.holds ? "" : `<p class="flag" style="color:var(--warn)">Fill in what it holds, or it can't be chosen.</p>`}${z.holds && z.estimated ? `<p class="sub">What it holds is an estimate from its weight. Type it in if you know better.</p>` : ""}</div>${field(z, "holds", unit === "each" ? "Holds" : `Holds, ${unit}`, z.holds && num(z.holds))}${field(z, "price", "Price", z.each?.toFixed(2))}<button class="linkish" data-do="dropsize" data-id="${id}" data-size="${z.id}">Remove</button></li>`).join("")}</ul>`
        : `<p class="sub">None yet, so the list goes by “${esc(x.package || "no package")}”. Duet fills these in when it looks up prices.</p>
      <div class="step"><label for="own">What one costs</label><input class="field" id="own" type="number" inputmode="decimal" min="0" step="any" value="${x.price ?? ""}" data-set="ownprice" data-id="${id}"></div>`}</div>`;
  }
  async do_brand({ id, brand }) { const { ok } = await this.call("set_brand", { ingredient: id, brand }); if (ok) this.toast(`Buying ${brand} from now on.`); }
  async do_wantbrands({ id }) { const { ok } = await this.call("set_brand", { ingredient: id, choose: true }); if (ok) this.toast("Duet will look for them on its next run."); }
  set_ownbrand({ id }, value) { if (value) this.do_brand({ id, brand: value }); }
  set_ownprice({ id }, value) { this.call("edit_ingredient", { ingredient: id, changes: { price: value ? Number(value) : null } }); }
  set_storesize({ id, size, k }, value) { if (value) this.call("edit_size", { ingredient: id, size, changes: { [k]: Number(value) } }); else this._refresh(); }
  do_dropsize({ id, size }) { this.call("edit_size", { ingredient: id, size, changes: { remove: true } }); }
  do_unpin({ id }) { this.call("edit_ingredient", { ingredient: id, changes: { pinned: false } }); }
}

class DinnersCard extends KitchenCard {
  constructor() { super(); this._dragging(); }
  draw() {
    // Redrawing would take away what's under the finger. It waits for the drop.
    if (this.held) { this._stale = true; return; }
    const v = this.view;
    const live = v.meals.filter((m) => !(m.slot === "Leftovers"));
    const picked = live.filter((m) => m.slot === "Confirmed" || m.slot === "Carry over");
    const next = addDays(v.shopping_week, 7);
    const isCurrent = v.week === v.shopping_week;
    const nights = new Set(picked.map((m) => m.day)).size;
    const opened = new Set([...this.page.querySelectorAll("details[open]")].map((d) => d.dataset.day));
    this._note(v);
    this.page.innerHTML = `<div class="top"><h1>Dinners, ${shortDate(v.week)} to ${shortDate(addDays(v.week, 6))}</h1>
      <span class="sub">${nights === 7 ? "Every night is planned" : `${count(7 - nights, "night")} still open`}. Click a dinner to read it, hold and drag it to a day.</span>
      ${isCurrent && v.next_week_ideas ? `<button class="btn" data-do="week" data-week="${next}">Look at next week (${count(v.next_week_ideas, "idea")})</button>` : ""}
      ${isCurrent ? "" : `<button class="btn" data-do="week" data-week="">Back to the current plan</button>`}
      ${isCurrent && v.calendar_week >= next ? `<button class="btn go" data-do="newweek" data-week="${v.calendar_week}">Start the week of ${shortDate(v.calendar_week)}</button>` : isCurrent && v.shopping_week <= v.calendar_week ? `<button class="btn" data-do="newweek" data-week="${next}">Start next week</button>` : ""}</div>
      ${v.calendar.error ? `<div class="note warn"><p>${esc(v.calendar.error)}</p></div>` : ""}
      ${v.calendar.taken.length ? `<div class="note"><p>The family calendar already has a dinner on ${v.calendar.taken.map((t) => `${shortDate(t.date)} (${esc(t.title)})`).join(", ")}, so yours isn't shown there. Remove that one from the calendar to show yours.</p></div>` : ""}
      ${this._tally(v.list.money, v.list.buy.length)}
      <div class="week">${DAYS.map((d, i) => this._day(d, addDays(v.week, i), live.filter((m) => m.day === d), opened.has(d))).join("")}</div>
      ${v.orders?.length ? `<details class="opts" data-day="orders" ${opened.has("orders") ? "open" : ""} style="margin-top:18px"><summary>What ${esc([...new Set(v.orders.map((o) => o.by))].join(" and "))} changed for you</summary><ul class="extra">${v.orders.map((o) => `<li><b style="font-weight:500">${esc(o.did)}</b><span class="sub" style="display:block">${esc(o.asked_by)}, ${new Date(o.at).toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}: “${esc(o.words)}”</span></li>`).join("")}</ul></details>` : ""}`;
  }
  /* Remembers what the last change did to the total, for as long as it takes to read. */
  _note(v) {
    const total = v.list.money.total, seen = this._seen;
    if (seen?.week === v.week && seen.priced && Math.abs(total - seen.total) >= 0.005) {
      this._moved = total - seen.total;
      clearTimeout(this._fade);
      this._fade = setTimeout(() => { this._moved = null; this.shadowRoot.querySelector(".moved")?.remove(); }, 8000);
    } else if (seen && seen.week !== v.week) this._moved = null;
    this._seen = { week: v.week, total, priced: v.list.money.priced };
  }
  _tally(m, things) {
    if (!m.priced) return "";
    const off = [m.unpriced.length && `${count(m.unpriced.length, "thing has", "things have")} no price yet`, m.stale.length && `${count(m.stale.length, "price is", "prices are")} over ${this.view.settings.stale_days} days old`].filter(Boolean).join(", ");
    return `<div class="tally" aria-live="polite"><b>${dollars(m.total)}</b>${this._moved ? `<span class="moved">${change(this._moved)}</span>` : ""}<span class="sub">for ${m.unpriced.length ? `${things - m.unpriced.length} of ${count(things, "thing")}` : count(things, "thing")} this week, at regular prices${off ? `. ${off}` : ""}</span></div>`;
  }
  _day(day, date, meals, open) {
    const v = this.view;
    const picked = meals.filter((m) => m.slot === "Confirmed" || m.slot === "Carry over");
    const options = meals.filter((m) => EFFORTS.includes(m.slot));
    const list = options.map((m) => `<li><button class="option" data-do="meal" data-drag="${m.id}" data-id="${m.id}">${this._img(m.photo, "512x512")}<b>${esc(m.title)}</b><span>${esc(m.slot)} effort${this._buying(m, true) ? `, ${this._buying(m, true).toLowerCase()}` : ""}${m.adds === null || !m.cost?.known ? "" : `, ${m.adds > 0.005 ? `adds ${dollars(m.adds)}` : "adds nothing to buy"}`}</span></button></li>`).join("")
      + (picked.some((m) => m.type === "Leftovers") ? "" : `<li><button class="option" data-do="leftovers" data-drag="leftovers" data-day="${day}"><b>Leftovers</b><span>Nothing to buy</span></button></li>`);
    return `<section class="day ${date === v.today ? "today" : ""}" data-drop="${day}"><h2>${LONG[day]}<span>${date === v.today ? "Today" : shortDate(date)}</span></h2>
      <div class="spot">${picked.map((m) => this._pick(m, date < v.today)).join("") || `<div class="empty">${v.meals.some((m) => EFFORTS.includes(m.slot)) ? "Drag a dinner here" : "Nothing planned. Open Recipes to add a dinner."}</div>`}</div>
      ${picked.length ? (list ? `<details class="opts" data-day="${day}" ${open ? "open" : ""}><summary>Other ideas</summary><ul>${list}</ul></details>` : "") : `<ul>${list}</ul>`}</section>`;
  }
  _pick(m, past) {
    const line = m.type === "Leftovers" ? "Nothing to buy" : m.cooked ? (m.rating ? `Cooked: ${m.rating.toLowerCase()}` : "Cooked") : past && m.slot === "Confirmed" ? "Did you cook it?" : m.slot === "Carry over" ? "Moving to next week"
      : m.already_bought ? "Already bought" : !m.recipe ? "No recipe linked" : m.makes ? `${this._part(m)}${num(m.makes)}${m.cost?.known ? `, about ${dollars(m.cost.total)}` : ""}` : "Needs its servings filled in";
    return `<button class="picked ${m.cooked ? "done" : m.slot === "Carry over" ? "carry" : ""}" data-do="meal" data-drag="${m.id}" data-id="${m.id}">${this._img(m.photo, "512x512")}<b>${esc(m.title)}</b><i>${esc(line)}</i>${m.already_bought || m.cooked || !this._buying(m) ? "" : `<i>${this._buying(m)}</i>`}</button>`;
  }
  _part(m) { const by = m.serves ? m.makes / m.serves : 1; return m.servings && by === 0.5 ? "Half, makes " : m.servings && by === 2 ? "Double, makes " : "Makes "; }
  _back() {
    const p = pin.due((x) => x.meal) || this._due;
    this._due = null;
    if (!p || this.dialog.open) return;
    if (this.view.meals.some((m) => m.id === p.meal)) { if (p.cook) this._recook(p); else this.do_meal({ id: p.meal }); }
    else if (p.week && p.week !== this.view.week && this.week !== p.week) { this._due = p; this.showWeek(p.week); }
    else { pin.clear(); this.toast(`${p.name} isn't planned any more, so it's unpinned.`); }
  }
  do_week({ week }) { this.showWeek(week || null); }
  do_newweek({ week }) {
    this.show(() => {
      const carry = this.view.meals.filter((m) => m.slot === "Carry over" && !m.cooked);
      const loose = this.view.meals.filter((m) => m.slot === "Confirmed" && m.type !== "Leftovers" && !m.cooked);
      return `<div class="sheet"><header><h1 id="dt">Start the week of ${shortDate(week)}?</h1></header>
        ${carry.length ? `<p>These move over and won't be bought again:</p><ul>${carry.map((m) => `<li>${esc(m.title)}</li>`).join("")}</ul>` : `<p>No dinners are marked to move over.</p>`}
        ${loose.length ? `<div class="note warn" style="margin:16px 0"><h2>${count(loose.length, "dinner was", "dinners were")} picked but not marked cooked</h2><p>Settle these first. One that stays behind and gets picked again later will have its ingredients bought again.</p><ul>${loose.map((m) => `<li class="step"><span style="flex:1 1 240px">${esc(m.title)}</span><button class="btn small" data-do="cooked" data-id="${m.id}" data-value="1">We cooked it</button><button class="btn small" data-do="over" data-id="${m.id}">Move to next week</button></li>`).join("")}</ul></div>` : ""}
        <p style="margin-top:12px">Pantry ticks and on-hand amounts start fresh.</p>
        <div class="acts"><button class="btn go" data-do="startweek" data-week="${week}">Start the week</button><button class="btn" data-do="close">Not yet</button></div></div>`;
    });
  }
  async do_startweek({ week }) { const { ok } = await this.call("start_week", { week }); if (ok) this.dialog.close(); }

  /* A dinner opened from the week: its recipe, with what you can do about the dinner around it. */
  do_meal({ id }) {
    this.form = null; this.edit = false;
    this.dialog.className = "big";
    this.show(async () => {
      const m = this.view.meals.find((x) => x.id === id);
      if (!m) return null;
      const picked = m.slot === "Confirmed" || m.slot === "Carry over", much = await this._much(m), plan = { above: picked ? this._tonight(m, much) : "", under: this._foot(m.day, picked, id), id, meal: picked && !m.cooked ? id : "", batches: m.makes && m.serves ? Math.round((m.makes / m.serves) * 1e4) / 1e4 : 1 };
      const why = m.why && !picked ? `<p style="margin-top:12px;max-width:70ch"><span class="sub">Why this one:</span> ${esc(m.why)}</p>` : "";
      const html = m.recipe && m.type !== "Leftovers" ? await this._recipe(m.recipe, { ...plan, above: plan.above || why + much }) : null;
      return html || `<div class="sheet"><header><h1 id="dt">${esc(m.title)}</h1><button class="btn small" data-do="close">Close</button></header>${m.type === "Leftovers" ? `<p class="sub">Nothing to buy.</p>` : `<p class="sub">This one has no recipe linked.</p>`}${why}${plan.above}${plan.under}</div>`;
    });
  }
  do_leftovers({ day }) {
    this.show(() => `<div class="sheet"><header><h1 id="dt">Leftovers</h1><button class="btn small" data-do="close">Close</button></header><p style="margin-bottom:20px">A night with nothing to buy and nothing to cook. It replaces what was picked for that day.</p>${this._foot(day, false, "leftovers")}</div>`);
  }
  _foot(day, picked, id) {
    return `<div class="foot"><span class="sub">${picked ? "Move it to" : "Put it on"}</span><div class="days">${DAYS.map((d) => `<button class="btn ${picked && d === day ? "on" : ""}" data-do="place" data-id="${id}" data-day="${d}" ${picked && d === day ? "disabled" : ""} aria-label="${picked ? "Move it to" : "Put it on"} ${LONG[d]}">${d}</button>`).join("")}</div></div>`;
  }
  /* How much of the recipe to make, and what each choice does to the list. */
  async _much(m) {
    if (!m.recipe || m.already_bought || m.cooked || !m.serves || m.type === "Leftovers") return "";
    const { ok, result } = await this.call("try_out", { week: this.view.week, meal: m.id });
    if (!ok) return "";
    const say = (b) => (b.on ? "" : result.known && Math.abs(b.cost) >= 0.005 ? change(b.cost) : b.packages ? `${count(Math.abs(b.packages), "package")} ${b.packages > 0 ? "more" : "fewer"}` : "the same packages");
    const all = result.batches.map((b) => ({ ...b, on: (m.servings ?? null) === b.servings || (m.servings !== null && m.servings === b.makes) }));
    return `<h2>How much to make</h2><div class="much">${all.map((b) => `<button class="btn ${b.on ? "on" : ""}" aria-pressed="${b.on}" data-do="batchof" data-id="${m.id}" data-servings="${b.servings ?? ""}"><b>${b.name}</b><span>Makes ${num(b.makes)}${b.on ? "" : `, ${say(b)}`}</span></button>`).join("")}</div>
      <div class="step"><label class="sub" for="makes">Or another number of servings</label><input class="field" id="makes" type="number" inputmode="decimal" min="0" step="any" value="${all.some((b) => b.on) ? "" : m.makes ?? ""}" data-set="makes" data-id="${m.id}"></div>`;
  }
  do_batchof({ id, servings }) { this._act(id, "servings", servings ? Number(servings) : null); }
  /* More than one dinner's worth: offer the first open night after it. */
  _spare(m) {
    const ours = this.view.settings.servings, nights = Math.floor((m.makes || 0) / ours + 1e-9) - 1;
    if (nights < 1 || m.slot !== "Confirmed" || m.type === "Leftovers" || this.view.meals.some((x) => x.leftovers_of === m.id)) return "";
    const day = DAYS.slice(DAYS.indexOf(m.day) + 1).find((d) => !this._on(d).length);
    return `<p style="margin-top:14px">It makes ${num(m.makes)} and you eat about ${num(ours)}, so there's enough for ${count(nights, "more dinner")}.</p>${day ? `<button class="btn small" style="margin-top:8px" data-do="spare" data-id="${m.id}" data-day="${day}">Plan the leftovers for ${LONG[day]}</button>` : ""}`;
  }
  async do_spare({ id, day }) {
    const { ok, result } = await this.call("place", { week: this.view.week, day, leftovers_of: id });
    if (ok) this.toast(result.said, { label: "Undo", run: () => this._undo(result.undo) });
  }
  _tonight(m, much) {
    const id = m.id, cook = m.type !== "Leftovers";
    return `<div class="tonight"><h2>${m.slot === "Carry over" ? "Moving to next week" : `Planned for ${LONG[m.day]}`}</h2>${m.why ? `<p style="max-width:70ch">${esc(m.why)}</p>` : ""}
      ${cook && m.choices.length && !m.already_bought ? `<h2>What to buy for it</h2>${this._choose(m)}<p class="sub" style="margin-top:10px">The shopping list follows what you pick.</p>` : ""}
      ${much}${this._spare(m)}
      <div class="acts" style="margin-top:14px">${cook ? `<button class="btn ${m.cooked ? "on" : ""}" data-do="cooked" data-id="${id}" data-value="${m.cooked ? "" : "1"}">${m.cooked ? "Cooked. Undo" : "We cooked it"}</button>${m.cooked ? RATINGS.map((r) => `<button class="btn ${m.rating === r ? "on" : ""}" data-do="rate" data-id="${id}" data-value="${m.rating === r ? "" : r}">${r}</button>`).join("") : ""}` : ""}
      ${cook && !m.cooked ? (m.slot === "Carry over" ? `<button class="btn" data-do="keep" data-id="${id}">Keep it this week</button>` : `<button class="btn" data-do="carry" data-id="${id}">Move to next week</button>`) : ""}
      <button class="btn" data-do="putback" data-id="${id}">Take it off ${LONG[m.day]}</button></div></div>`;
  }
  async place(id, day) {
    const { ok, result } = await this.call("place", { week: this.view.week, day, ...(id === "leftovers" ? {} : { meal: id }) });
    if (ok && result.said) this.toast(result.said, { label: "Undo", run: () => this._undo(result.undo) });
    return ok;
  }
  async do_place({ id, day }) { if (await this.place(id, day)) { const t = this.toaster; this.dialog.close(); this.shadowRoot.append(t); } }
  do_keep({ id }) { this._act(id, "confirm"); }

  /* Dragging. A mouse picks a dinner up as soon as it moves with the button down. A finger has to rest
     on it for a moment first, so that swiping over the page still scrolls it. */
  _dragging() {
    this.shadowRoot.insertBefore(Object.assign(document.createElement("div"), { id: "strip" }), this.dialog);
    this.strip = this.shadowRoot.getElementById("strip");
    this._moves = (e) => this._drag(e);
    this._ends = (e) => this._drop(e);
    this._keys = (e) => { if (e.key === "Escape" && this.held?.on) { e.preventDefault(); e.stopPropagation(); this._drop(e); } };
    this.page.addEventListener("pointerdown", (e) => this._hold(e));
    this.page.addEventListener("dragstart", (e) => e.preventDefault());
    this.page.addEventListener("contextmenu", (e) => { if (this.held?.touch) e.preventDefault(); });
    this.page.addEventListener("touchmove", (e) => { if (this.held?.on) e.preventDefault(); }, { passive: false });
  }
  disconnectedCallback() { this._drop({}); super.disconnectedCallback(); }
  _hold(e) {
    const el = e.target.closest("[data-drag]");
    if (this.held) { this._drop({}); return; }
    if (!el || e.button || !e.isPrimary) return;
    this.held = { el, id: el.dataset.drag, from: el.closest("[data-drop]").dataset.drop, pointer: e.pointerId, touch: e.pointerType === "touch", x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, on: false, moved: false };
    if (this.held.touch) this.held.timer = setTimeout(() => { navigator.vibrate?.(15); this._lift(); }, 320);
    for (const [n, f] of [["pointermove", this._moves], ["pointerup", this._ends], ["pointercancel", this._ends], ["keydown", this._keys]]) window.addEventListener(n, f, true);
  }
  _lift() {
    const h = this.held, m = this.view.meals.find((x) => x.id === h.id);
    h.on = true;
    h.picked = !!m && !EFFORTS.includes(m.slot);
    h.ghost = document.createElement("div");
    h.ghost.id = "ghost";
    h.ghost.innerHTML = `${esc(m ? m.title : "Leftovers")}<span></span>`;
    this.shadowRoot.append(h.ghost);
    h.el.classList.add("lifted");
    this.page.classList.add("dragging");
    this.strip.innerHTML = DAYS.map((d) => { const on = this._on(d); return `<div data-drop="${d}" class="${on.length ? "full" : ""}">${d}<span>${on.length ? "Planned" : "Open"}</span></div>`; }).join("");
    this.strip.classList.add("show");
    this._over();
    // What each day would do to the total. It arrives a moment later, and the label picks it up.
    if (this.view.list.money.priced) this.call("try_out", { week: this.view.week, ...(m ? { meal: m.id } : {}) }).then(({ ok, result }) => { if (ok && result.known && this.held === h) { h.days = result.days; this._over(); } });
  }
  _on(day) { return this.view.meals.filter((m) => m.day === day && m.id !== this.held?.id && (m.slot === "Confirmed" || m.slot === "Carry over")); }
  _drag(e) {
    const h = this.held;
    if (!h || e.pointerId !== h.pointer) return;
    h.x = e.clientX; h.y = e.clientY;
    const far = Math.hypot(h.x - h.sx, h.y - h.sy) > (h.touch ? 10 : 6);
    if (!h.on) {
      if (!far) return;
      if (h.touch) { this._drop({}); return; }
      this._lift();
    }
    h.moved ||= far;
    e.preventDefault();
    this._over();
  }
  /* Which day is under it. On its own day an idea has to be over the dinner's spot, or a slip of the hand would pick it. */
  _over() {
    const h = this.held, hit = this.shadowRoot.elementFromPoint(h.x, h.y)?.closest?.("[data-drop]");
    let day = hit?.dataset.drop || null;
    if (day === h.from && (h.picked || (hit.classList.contains("day") && !this._within(hit.querySelector(".spot"), h)))) day = null;
    h.day = day;
    this.shadowRoot.querySelectorAll(".over").forEach((x) => x.classList.remove("over"));
    if (day) { hit.classList.add("over"); hit.querySelector(".spot")?.classList.add("over"); }
    const there = day ? this._on(day) : [], other = there.find((m) => h.picked || (m.slot === "Confirmed" && !m.added)) || null;
    h.ghost.lastElementChild.textContent = !day ? "Drop it on a day" : !other ? (there.length ? `${LONG[day]}, beside ${there[0].title}` : LONG[day]) : h.picked ? `${LONG[day]}, trades with ${other.title}` : `${LONG[day]}, instead of ${other.title}`;
    if (day && h.days && !(h.picked && !other)) h.ghost.lastElementChild.append(document.createElement("br"), `${change(h.days[day])}${Math.abs(h.days[day]) >= 0.005 ? " this week" : ""}`);
    const w = h.ghost.offsetWidth, tall = h.ghost.offsetHeight, up = h.touch ? tall + 26 : -14;
    h.ghost.style.transform = `translate(${Math.max(6, Math.min(h.x + (h.touch ? -w / 2 : 14), innerWidth - w - 6))}px, ${Math.max(6, Math.min(h.y - up, innerHeight - tall - 6))}px)`;
  }
  _within(el, { x, y }) { const r = el.getBoundingClientRect(); return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom; }
  _drop(e) {
    const h = this.held;
    if (!h || (e.pointerId !== undefined && e.pointerId !== h.pointer)) return;
    clearTimeout(h.timer);
    for (const [n, f] of [["pointermove", this._moves], ["pointerup", this._ends], ["pointercancel", this._ends], ["keydown", this._keys]]) window.removeEventListener(n, f, true);
    this.held = null;
    if (h.on) {
      // The browser calls the end of a drag a click as well.
      this._skip = true;
      setTimeout(() => { this._skip = false; }, 60);
      h.ghost.remove();
      h.el.classList.remove("lifted");
      this.page.classList.remove("dragging");
      this.strip.classList.remove("show");
      this.shadowRoot.querySelectorAll(".over").forEach((x) => x.classList.remove("over"));
      if (e.type === "pointerup" && !h.moved) this["do_" + h.el.dataset.do](h.el.dataset, h.el);
      else if (e.type === "pointerup" && h.day) this.place(h.id, h.day);
    }
    if (this._stale) { this._stale = false; setTimeout(() => this.feed && this._draw()); }
  }
  _click(e) { if (this._skip) { e.preventDefault(); return; } super._click(e); }

  do_pickone({ id, group, options }) { this._act(id, "pick", { group, options: JSON.parse(options) }); }
  _act(id, action, value) { return this.call("meal", { meal: id, action, ...(value === undefined ? {} : { value }) }); }
  async do_cooked({ id, value }) { const { ok } = await this._act(id, "cooked", !!value); if (ok && value) this._done(id); }
  do_over({ id }) { this._act(id, "carry_over"); }
  do_rate({ id, value }) { this._act(id, "rate", value || null); }
  set_makes({ id }, value) { if (value) this._act(id, "servings", Number(value)); }
  async do_carry({ id }) { const { ok } = await this._act(id, "carry_over"); if (ok) { this.dialog.close(); } }
  async do_putback({ id }) { const { ok } = await this._act(id, "put_back"); if (ok) this.dialog.close(); }
}

class GroceriesCard extends KitchenCard {
  constructor() { super(); this.expanded = new Set(); this.extra = false; }
  draw() {
    // The extra list has everything the week's list has, so one page shows either.
    const v = this.extra ? { ...this.view, ...this.view.extra, recipes_all: this.view.recipes, week: "extra" } : this.view, l = v.list, a = v.approval;
    const all = this.view.extra.recipes.length, some = (x) => (x.day ? `, ${LONG[x.day]}` : "");
    const aisles = Map.groupBy ? Map.groupBy(l.buy, (x) => x.category || "Other") : l.buy.reduce((m, x) => m.set(x.category || "Other", [...(m.get(x.category || "Other") || []), x]), new Map());
    const staples = l.have.filter((x) => x.staple), rest = l.have.filter((x) => !x.staple);
    const when = a && new Date(a.at).toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" });
    const stale = a && a.changes.length;
    this.page.innerHTML = `<div class="chips"><button class="btn ${this.extra ? "" : "on"}" data-do="which" aria-pressed="${!this.extra}">This week</button><button class="btn ${this.extra ? "on" : ""}" data-do="which" data-extra="1" aria-pressed="${this.extra}">Extra shopping${all ? ` (${all})` : ""}</button></div>
      <div class="top"><h1>${this.extra && !all ? "Extra shopping" : `${count(l.buy.length, "thing")} to buy for ${count(l.meals.length, this.extra ? "recipe" : "dinner")}`}</h1><span class="sub">${this.extra ? "Outside the week's plan" : `Week of ${shortDate(v.week)}`}</span>
      ${this.extra && !all ? "" : a && !stale ? `<button class="btn" data-do="withdraw">Take back approval</button>` : `<button class="btn go" data-do="approve" data-seen="${l.fingerprint}" ${l.problems.length || !l.buy.length ? "disabled" : ""}>${stale ? "Approve the changes" : "Approve this list"}</button>`}</div>
      ${this._money(l)}${this.extra ? this._recipes(v) : ""}
      ${l.problems.length ? `<div class="note bad"><h2>Fix ${l.problems.length === 1 ? "this" : "these"} before approving</h2><ul>${l.problems.map((p) => `<li><b>${esc(p.title)}</b>${some(p)}: ${esc(p.text)}${p.recipe ? ` <button class="linkish" data-do="recipe" data-id="${p.recipe}">Open the recipe</button>` : ""}</li>`).join("")}</ul></div>` : ""}
      ${l.notices.length ? `<div class="note warn"><h2>Check before you shop</h2><ul>${l.notices.map((x) => `<li><b>${esc(x.title)}</b>${some(x)}: ${esc([x.review && `${x.review.by} ${x.review.new ? "added" : "changed"} this recipe and nobody has checked it yet.`, x.missing.length && `${x.missing.join("; ")} ${x.missing.length === 1 ? "isn't" : "aren't"} on this list.`, ...x.amounts].filter(Boolean).join(" "))} <button class="linkish" data-do="recipe" data-id="${x.recipe}">Open the recipe</button></li>`).join("")}</ul></div>` : ""}
      ${a ? (stale ? `<div class="note warn"><h2>Changed since ${esc(a.by)} approved it ${when}</h2><ul>${a.changes.map((c) => `<li>${esc(c)}</li>`).join("")}</ul></div>` : `<div class="note"><h2>Approved by ${esc(a.by)}, ${when}</h2>${a.words ? `<p>“${esc(a.words)}”</p>` : ""}</div>`) : ""}
      ${v.cart ? this._cart(v.cart) : ""}
      ${l.buy.length ? `<div class="aisles">${[...aisles].map(([name, items]) => `<section class="aisle"><h2>${esc(name)}</h2><ul>${items.map((x) => this._item(x)).join("")}</ul></section>`).join("")}</div>` : this.extra ? "" : `<p class="sub">Pick some dinners and their ingredients show up here.</p>`}
      ${staples.length || rest.length ? `<h2 class="sec" style="margin-top:12px">Already in the house?</h2><p class="sub" style="padding:8px 0">${this.extra ? "These recipes" : "These dinners"} also use the things below. Untick anything you're out of and it goes on the list.${this.extra ? " These ticks are separate from the week's." : ""}</p>
      <div class="aisles"><ul>${[...rest, ...staples].map((x) => this._item(x)).join("")}</ul></div>` : ""}`;
  }
  _money(l) {
    const m = l.money;
    if (!l.buy.length) return "";
    if (!m.priced) return `<p class="sub" style="margin:-8px 0 18px">No prices yet. Duet fills them in when it looks up the store, or open something below to add one.</p>`;
    const off = [m.unpriced.length && `${count(m.unpriced.length, "thing has", "things have")} no price yet`, m.stale.length && `${count(m.stale.length, "price is", "prices are")} over ${this.view.settings.stale_days} days old`].filter(Boolean).join(", ");
    return `<div class="tally"><b>${dollars(m.total)}</b><span class="sub">at regular prices${m.oldest ? `, the oldest from ${shortDate(m.oldest)}` : ""}${off ? `. ${off}` : ""}</span></div>`;
  }
  _cart(c) {
    const when = new Date(c.at).toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" });
    const off = c.lines.filter((x) => x.status !== "ok"), sizes = c.lines.filter((x) => x.learn && !x.learned && !off.includes(x));
    if (c.old) return `<div class="note warn"><h2>The cart was filled from an earlier list</h2><p>${esc(c.by)} checked it ${when}, and the list has changed since. Have it checked again before you order.</p></div>`;
    const keep = (x) => x.learn && !x.learned ? `<button class="linkish" data-do="learn" data-id="${x.ingredient}">Use this size from next week on</button>` : "";
    const row = (x) => `<li><b>${esc(x.name)}</b>: ${esc(x.text)}${x.got ? `<p class="sub">In the cart: ${esc(x.got)}. List: ${esc(x.asked)}.</p>` : `<p class="sub">List: ${esc(x.asked)}.</p>`}${x.note ? `<p class="sub">${esc(c.by)}: ${esc(x.note)}</p>` : ""}${keep(x)}</li>`;
    return `<div class="note cart ${off.length || c.extras.length ? "warn" : ""}"><h2>${off.length ? `${count(off.length, "thing")} in the store cart to look at` : c.extras.length ? "The store cart covers the list, with something extra" : "The store cart covers the whole list"}</h2>
      <p class="sub">${esc(c.by)} reported the cart ${when}. ${c.lines.length - off.length} of ${c.lines.length} match.${c.total ? ` It comes to ${dollars(c.total)}${c.without_price ? `, without ${count(c.without_price, "thing")} that had no price` : ""}.` : ""}</p>
      ${off.length ? `<ul>${off.map(row).join("")}</ul>` : ""}
      ${c.extras.length ? `<p style="margin-top:10px">Not on the list: ${esc(c.extras.map((x) => x.got).join("; "))}</p>` : ""}
      ${sizes.length ? `<details class="opts"><summary>${count(sizes.length, "package is", "packages are")} a different size than the list expected</summary><ul>${sizes.map((x) => `<li><b>${esc(x.name)}</b>: ${esc(x.learn.package)}, the list expected ${esc(x.asked.replace(/^[^×]*× /, ""))}. ${keep(x)}</li>`).join("")}</ul></details>` : ""}</div>`;
  }
  do_learn({ id }) { this.call("learn_size", { week: this._which(), ingredient: id }); }
  _item(x) {
    const covered = !x.have_it && !x.packages;
    const open = this.expanded.has(x.ingredient);
    const need = amount(x.need, x.unit);
    return `<li class="item"><button class="tick" data-do="have" data-id="${x.ingredient}" data-value="${x.have_it ? "" : "1"}" aria-pressed="${x.have_it || covered}" aria-label="${esc(x.name)} is in the house" ${covered ? "disabled" : ""}></button>
      <button class="what" data-do="expand" data-id="${x.ingredient}" aria-expanded="${open}">${x.packages && !x.have_it && x.cost !== null ? `<span class="cost">${dollars(x.cost)}</span>` : ""}<b>${esc(x.name)}</b>${x.packages && !x.have_it ? `<span class="buy">${(x.products?.length ? x.products.map((p) => [p.count, p.size]) : [[x.packages, x.package]]).map(([n, size]) => /^each$/i.test(size) ? `<b>${n}</b> each` : `<b>${n}</b> × ${esc(size)}`).join(" and ")}${x.brand && x.brand.toLowerCase() !== this.view.settings.brand.toLowerCase() ? `, ${esc(x.brand)}` : ""}</span>` : ""}
      <span class="sub">${x.have_it ? `Need ${need}` : covered ? `Need ${need}, you have ${amount(x.on_hand, x.unit)}` : `Need ${need}${x.on_hand ? `, have ${amount(x.on_hand, x.unit)}` : ""}${x.left > 0 ? `, ${amount(x.left, x.unit)} left over` : ", uses it all"}`}</span>${x.forms ? `<span class="sub">In one piece, for ${esc(x.forms.map((f) => `${amount(f.need, x.unit)}${/^(block|wedge)$/.test(f.form) ? "" : ` ${f.form}`}`).join(" and "))}</span>` : ""}</button>
      ${open ? `<div class="detail"><ul>${x.uses.map((u) => `<li>${u.day ? `${LONG[u.day]}, ` : ""}${esc(u.title)}: ${amount(u.qty, x.unit)}${u.as_written ? ` <span class="sub">(recipe says “${esc(u.as_written)}”${u.share < 1 ? `, and you're buying ${u.share === 0.5 ? "half" : "part"} of it` : ""})</span>` : ""}</li>`).join("")}</ul>
      <div class="step"><label for="h${x.ingredient}">On hand</label><input class="field" id="h${x.ingredient}" type="number" inputmode="decimal" min="0" step="any" value="${(x.forms ? x.own_on_hand : x.on_hand) ?? ""}" data-set="onhand" data-id="${x.ingredient}"><span class="sub">${esc(x.unit === "count" ? "" : x.unit)}</span></div>
      ${x.products?.length ? `<p style="margin-top:12px">${esc(x.products.map((p) => p.product).filter((p, i, all) => all.indexOf(p) === i).join(" and "))}</p>${x.why ? `<p class="sub">${esc(x.why)}</p>` : ""}${x.priced_at ? `<p class="sub">Price from ${shortDate(x.priced_at)}.</p>` : ""}` : `<div class="step"><label for="p${x.ingredient}">One package holds</label><input class="field" id="p${x.ingredient}" type="number" inputmode="decimal" min="0" step="any" value="${x.package_size}" data-set="size" data-id="${x.ingredient}"><span class="sub">${esc(x.unit === "count" ? "" : x.unit)}</span></div>
      ${x.size_checked ? `<p class="sub" style="margin-top:8px">Package size checked against the store.</p>` : x.products?.length ? `<p class="sub" style="margin-top:8px">How much is in it is an estimate from its weight.</p>` : `<button class="linkish" data-do="sizeok" data-id="${x.ingredient}">This size is a guess. Mark it as right</button>`}`}
      <div><button class="btn small" style="margin-top:10px" data-do="store" data-id="${x.ingredient}">Brand, sizes and price</button></div></div>` : ""}</li>`;
  }
  do_expand({ id }) { this.expanded.has(id) ? this.expanded.delete(id) : this.expanded.add(id); this.draw(); }
  _recipes(v) {
    const on = new Set(v.recipes.map((m) => m.recipe));
    const past = v.past.map((p) => `<li class="step"><span style="flex:1 1 260px"><b>${shortDate(p.at.slice(0, 10))}</b> ${esc(p.recipes.map((x) => `${x.title}${x.servings ? ` for ${num(x.servings)}` : ""}`).join(", "))}${p.bought.length ? `<details class="opts"><summary>${count(p.bought.length, "thing")} bought</summary><p class="sub">${esc(p.bought.join("; "))}</p></details>` : ""}</span><button class="btn small" data-do="again" data-id="${p.id}">Use it again</button></li>`).join("");
    return `${v.recipes.length ? `<ul class="extra">${v.recipes.map((m) => `<li><div class="step"><button class="linkish" style="flex:1 1 220px;text-align:left" data-do="recipe" data-id="${m.recipe}">${esc(m.title)}</button><span class="step" style="margin:0;flex-wrap:nowrap"><label class="sub" for="x${m.id}">Servings</label><input class="field" id="x${m.id}" type="number" inputmode="decimal" min="0" step="any" value="${m.makes ?? ""}" data-set="extraservings" data-id="${m.id}"></span><button class="btn small" data-do="extraoff" data-id="${m.id}" aria-label="Take ${esc(m.title)} off">Take off</button></div>${this._choose(m)}</li>`).join("")}</ul>`
      : `<p class="sub">For a party, a weekend cook or a recipe you want to try. It has its own list and its own ticks, so the week's shopping stays as it is.</p>`}
      <div class="acts" style="margin:14px 0 22px"><select class="field" data-set="extraadd" aria-label="Add a recipe" style="width:auto;max-width:100%"><option value="">Add a recipe</option>${v.recipes_all.filter((x) => !on.has(x.id)).map((x) => `<option value="${x.id}">${esc(x.name)}</option>`).join("")}</select>
      ${v.recipes.length ? `<button class="btn" data-do="extraclear">Done, clear this list</button>` : ""}</div>
      ${past && !v.recipes.length ? `<h2 class="sec">Earlier</h2><ul>${past}</ul>` : ""}`;
  }
  do_which({ extra }) { this.extra = !!extra; this.draw(); }
  do_pickone({ id, group, options }) { this.call("extra_change", { entry: id, action: "pick", value: { group, options: JSON.parse(options) } }); }
  set_extraadd(_, value) { if (value) this.call("extra_add", { recipe: value }); }
  set_extraservings({ id }, value) { this.call("extra_change", { entry: id, action: "servings", value: value ? Number(value) : null }); }
  do_extraoff({ id }) { this.call("extra_change", { entry: id, action: "remove" }); }
  async do_extraclear() { const { ok } = await this.call("extra_clear"); if (ok) this.toast("Cleared. It's kept below in case you want it again."); }
  do_again({ id }) { this.call("extra_again", { run: id }); }
  // What's in the house is kept apart for the extra list. Package sizes are the same everywhere.
  _set(id, changes) { return this.call(this.extra && ("have_it" in changes || "on_hand" in changes) ? "extra_house" : "ingredient", { ingredient: id, changes }); }
  do_have({ id, value }) { this._set(id, { have_it: !!value }); }
  do_sizeok({ id }) { this._set(id, { size_checked: true }); }
  set_onhand({ id }, value) { this._set(id, { on_hand: value === "" ? null : Number(value) }); }
  set_size({ id }, value) { if (value) this._set(id, { package_size: Number(value) }); }
  _which() { return this.extra ? "extra" : this.view.week; }
  do_approve({ seen }) { this.call("approve", { week: this._which(), fingerprint: seen }); }
  do_withdraw() { this.call("withdraw", { week: this._which() }); }
}

class RecipesCard extends KitchenCard {
  constructor() { super(); this.find = ""; this.filter = { tier: null, meal: "Dinner", effort: null }; }
  draw() {
    if (!this.page.querySelector("#find")) {
      this.page.innerHTML = `<div class="top"><h1>Recipes</h1><input class="field find" id="find" type="search" placeholder="Search by name or ingredient" aria-label="Search by name or ingredient" value="${esc(this.find)}"></div><div id="look"></div><div class="chips" id="chips"></div><div id="book"></div>`;
      this.page.querySelector("#find").addEventListener("input", (e) => { this.find = e.target.value; this._list(); });
    }
    this._list();
  }
  _list() {
    const f = this.filter, chip = (k, v, t = v) => `<button class="btn small ${f[k] === v ? "on" : ""}" aria-pressed="${f[k] === v}" data-do="filter" data-k="${k}" data-v="${v}">${t}</button>`;
    this.page.querySelector("#chips").innerHTML = ["Dinner", "Breakfast", "Lunch", "Snack", "Drink"].map((m) => chip("meal", m)).join("") + TIERS.map((t) => chip("tier", t)).join("") + EFFORTS.map((e) => chip("effort", e, `${e} effort`)).join("");
    const fresh = this.view.recipes.filter((r) => r.review);
    this.page.querySelector("#look").innerHTML = fresh.length ? `<div class="note"><h2>${count(fresh.length, "recipe")} to look over</h2><ul>${fresh.map((r) => `<li><button class="linkish" data-do="recipe" data-id="${r.id}">${esc(r.name)}</button> <span class="sub">${r.review.new ? "added" : "changed"} by ${esc(r.review.by)}</span></li>`).join("")}</ul></div>` : "";
    const words = this.find.toLowerCase().split(/\s+/).filter(Boolean);
    // A search looks everywhere, whatever meal is chosen.
    const found = this.view.recipes.filter((r) => (words.length || !f.meal || r.meal_types.includes(f.meal)) && (!f.tier || r.tier === f.tier) && (!f.effort || r.effort === f.effort)
      && words.every((w) => (r.name + " " + (r.protein || "") + " " + r.items.join(" ")).toLowerCase().includes(w)));
    this.page.querySelector("#book").innerHTML = found.length ? `<p class="sub" style="margin-bottom:6px">${count(found.length, "recipe")}</p><ul class="book">${found.map((r) => `<li><button class="entry ${r.photo ? "pic" : ""}" data-do="recipe" data-id="${r.id}"><div><b>${esc(r.name)}</b><span>${esc([r.effort && `${r.effort} effort`, r.total_time && !/^not listed/i.test(r.total_time) && r.total_time.split(" (")[0], r.cost?.known && `about ${dollars(r.cost.total)}`].filter(Boolean).join(", "))}</span>${r.servings ? "" : `<span class="flag"> Needs its servings filled in</span>`}${r.missing ? `<span class="flag"> ${count(r.missing, "ingredient")} to add</span>` : ""}${r.warnings ? `<span class="flag"> ${count(r.warnings, "amount")} to check</span>` : ""}</div>${this._img(r.photo, "256x256")}</button></li>`).join("")}</ul>` : `<p class="sub">Nothing matches. Clear a filter or try another word.</p>`;
    this.page.querySelector("#save")?.remove();
    if (this.view.admin) this.page.insertAdjacentHTML("beforeend", `<div class="acts" id="save"><button class="btn small" data-do="save">Save a copy of everything</button><button class="btn small" data-do="pickfile">Add recipe text from a file</button><input type="file" accept=".json,application/json" hidden data-file></div>`);
  }
  do_filter({ k, v }) { this.filter[k] = this.filter[k] === v ? null : v; this._list(); }
}

const CARDS = [
  ["family-kitchen-dinners-card", DinnersCard, "Family Kitchen: dinners", "Pick the week's dinners."],
  ["family-kitchen-groceries-card", GroceriesCard, "Family Kitchen: groceries", "What to buy for the dinners you picked."],
  ["family-kitchen-recipes-card", RecipesCard, "Family Kitchen: recipes", "Find a recipe, read it, plan it."],
];
window.customCards = window.customCards || [];
for (const [tag, cls, name, description] of CARDS) {
  if (!customElements.get(tag)) customElements.define(tag, cls);
  if (!window.customCards.some((c) => c.type === tag)) window.customCards.push({ type: tag, name, description });
}

export { AISLES, DAYS, DinnersCard, EFFORTS, dollars, GroceriesCard, KitchenCard, LONG, TIERS, UNIT_NAMES, count, esc, link, num, pin, shortDate };
