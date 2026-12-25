// Chooses the page from the address (#/wafers?answer=Donut) and shows loading and error states.
// A page function fills the room and returns a function that runs when the room is on the screen.
// That function may return another one, which draws the canvases and charts again after a resize.
import { html, isPhone, memory, put } from "./core.js";
import { closeWafer, openWafer } from "./wafer.js";
import { findBox } from "./find.js";
import { openWords } from "./words.js";
import overview from "./overview.js";
import lots from "./lots.js";
import lot from "./lot.js";
import wafers from "./wafers.js";
import check from "./check.js";
import tryIt from "./try.js";
import quality from "./quality.js";
import ideas from "./ideas.js";
import about from "./about.js";

// address: [page function, title, the page that "Back" on a phone goes to]
const PAGES = {
  overview: [overview, "Overview"], lots: [lots, "Lots"], lot: [lot, "One lot", "lots"], wafers: [wafers, "Wafers"], check: [check, "Check", "overview"],
  try: [tryIt, "Try it"], quality: [quality, "Model"], ideas: [ideas, "AI ideas", "overview"], about: [about, "About", "overview"],
};
const LINKS = {     // the menu; the last number says if it is also in the bar at the bottom of a phone
  overview: ["Overview", '<path d="M4 20V10m6 10V4m6 16v-7m6 7H2"/>', 1], lots: ["Lots", '<path d="m3 7 9-4 9 4-9 4zm0 5 9 4 9-4M3 17l9 4 9-4"/>', 1],
  wafers: ["Wafers", '<circle cx="12" cy="12" r="9"/><path d="M8 9h.01M13 8h.01M15 13h.01M10 14h.01"/>', 1], check: ["Check", '<path d="m8 12 3 3 6-7"/><rect x="3" y="3" width="18" height="18" rx="2"/>', 0],
  try: ["Try it", '<path d="m4 20 4-1L19 8l-3-3L5 16z"/>', 1], quality: ["Model", '<path d="m12 3 8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6zm-3.500 9 2.500 2.500 4.500-5"/>', 1],
  ideas: ["AI ideas", '<path d="M9 18h6m-5 3h4M12 3a6 6 0 0 0-4 10.500c1 1 1 2 1 2h6s0-1 1-2A6 6 0 0 0 12 3z"/>', 0],
};
const main = document.getElementById("main"), title = document.getElementById("title"), back = document.getElementById("back");
document.getElementById("links").innerHTML = Object.entries(LINKS).map(([page, [name, path, phone]]) =>
  `<a href="#/${page}" class="${phone ? "" : "wide"}"><svg viewBox="0 0 24 24" aria-hidden="true">${path}</svg><span>${name}</span></a>`).join("");

// On a phone only the middle part scrolls, so that both bars stay. On a computer the whole page scrolls.
const scroller = () => (isPhone() ? main : document.scrollingElement);
const places = memory(true, "places");
let returning = false;       // "‹ Lots" on a phone: open the page as it was left
back.addEventListener("click", () => { returning = back.hash !== location.hash; });
let turn = 0, redraw = null, steps = history.state?.step ?? 0, leaving = false;
let later;
const remember = () => { if (leaving) return; clearTimeout(later); const at = scroller().scrollTop, key = main.dataset.address; later = setTimeout(() => places.set(`scroll ${key}`, at), 80); };
main.addEventListener("scroll", remember, { passive: true });
addEventListener("scroll", remember, { passive: true });

export function go(page, values = {}) {
  const query = new URLSearchParams(Object.entries(values).filter(([, v]) => v !== "" && v != null)).toString();
  location.hash = `#/${page}${query ? `?${query}` : ""}`;
}

async function show() {
  closeWafer();
  const [name, query] = location.hash.replace(/^#\/?/, "").split("?");
  const key = Object.hasOwn(PAGES, name) ? name : "overview";
  const [page, pageTitle, parent] = PAGES[key];
  // An address that was open before has a number in the history. Then the page opens as it was left.
  const known = history.state?.step != null, travel = known || returning;
  returning = false;
  if (!known) history.replaceState({ ...history.state, step: ++steps }, "");
  const mine = ++turn, mind = memory(travel);
  const active = main.contains(document.activeElement) ? document.activeElement : null;
  const samePage = main.dataset.page === key;
  main.setAttribute("aria-busy", "true");
  leaving = true;
  redraw = null;
  main.dataset.page = key;
  const head = (text) => { title.textContent = text; document.title = `${text} · Wafer defect detector`; };
  head(pageTitle);
  back.hidden = !parent;
  if (parent) { back.href = places.get(`last ${parent}`, `#/${parent}`); put(back, html`<span aria-hidden="true">‹</span> ${PAGES[parent][1]}`); }
  const inMenu = LINKS[key] && (LINKS[key][2] || !isPhone()) ? key : parent;       // a page that is not in the menu marks its parent
  document.querySelectorAll("#links a").forEach((a) => { if (a.getAttribute("href") === `#/${inMenu}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  if (!samePage) { put(main, html`<p class="loading">Loading</p>`); scroller().scrollTop = 0; }
  const room = document.createElement("div");
  room.className = `page ${key}`;
  const current = () => mine === turn;
  try {
    const ready = await page(room, new URLSearchParams(query), { go, mind, head, current, travel });
    if (!current()) return;
    main.replaceChildren(room);
    main.dataset.address = location.hash;
    places.set(`last ${key}`, location.hash || "#/overview");
    main.removeAttribute("aria-busy");
    redraw = ready?.() ?? null;
    hints();
    if (active) {
      const field = samePage && active.name && room.querySelector(`[name="${active.name}"]`);
      (field || main).focus({ preventScroll: true });
    }
    if (travel) scroller().scrollTop = places.get(`scroll ${location.hash}`, 0);
    else if (!active?.closest("form")) scroller().scrollTop = 0;
  } catch (e) {
    if (!current()) return;
    console.error(e);
    main.removeAttribute("aria-busy");
    put(main, html`<div class="page"><div class="card message" role="alert"><h2>This page could not be loaded</h2><p>${e.message}</p><button class="main" id="again">Try again</button></div></div>`);
    document.getElementById("again").addEventListener("click", () => { delete main.dataset.page; show(); });
  } finally {
    if (current()) leaving = false;
  }
}

// "Swipe the table" is only shown if the table is wider than its box.
function hints() { main.querySelectorAll(".swipe").forEach((p) => { p.hidden = p.nextElementSibling.scrollWidth <= p.nextElementSibling.clientWidth; }); }

document.querySelector(".skip").addEventListener("click", (e) => { e.preventDefault(); main.focus(); });
document.getElementById("words").addEventListener("click", () => openWords());
findBox(document.getElementById("find-top"));
main.addEventListener("click", (e) => {
  const tile = e.target.closest("[data-open]"), word = e.target.closest("[data-word]");
  if (tile) openWafer(tile.dataset.open, [...main.querySelectorAll("[data-open]")].map((b) => b.dataset.open));
  if (word) openWords(word.dataset.word);
});
// A second tap on the open page in the bar goes back to the top.
document.getElementById("links").addEventListener("click", (e) => { if (e.target.closest("a")?.hash === location.hash) { e.preventDefault(); scroller().scrollTo({ top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); } });
let wait, width = innerWidth;
addEventListener("resize", () => {
  if (innerWidth === width) return;     // a phone also reports a resize when its keyboard opens
  width = innerWidth;
  clearTimeout(wait);
  wait = setTimeout(() => { redraw?.(); hints(); }, 200);
});
// Canvases in a closed part have no size yet. Draw them when it opens.
main.addEventListener("toggle", () => { redraw?.(); hints(); }, true);
addEventListener("hashchange", show);
show();
