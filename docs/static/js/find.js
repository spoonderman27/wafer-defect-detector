// One field for the number of a wafer or a lot. The answer comes while somebody types.
import { api } from "./source.js";
import { html, put, some, typeName } from "./core.js";
import { openWafer } from "./wafer.js";

export function findBox(box) {
  put(box, html`<form class="find" role="search"><input type="search" name="find" inputmode="numeric" placeholder="Wafer or lot number" aria-label="Find a wafer or a lot by its number" autocomplete="off" enterkeyhint="search"><div class="found" role="status" hidden></div></form>`);
  const form = box.firstElementChild, field = form.find, found = form.querySelector(".found");
  let wait, mine = 0;
  const close = () => { found.hidden = true; };
  const look = async () => {
    const text = field.value.trim(), turn = ++mine;
    if (!text) { close(); return []; }
    let d;
    try { d = await api(`find?${new URLSearchParams({ text })}`); } catch (e) { d = { error: e.message }; }
    if (turn !== mine) return [];
    put(found, d.error ? html`<p>${d.error}</p>` : html`
      ${d.lot ? html`<a href="#/lot?name=${d.lot.lot}"><strong>Lot ${d.lot.lot.slice(3)}</strong><span>${d.lot.defects} of ${some(d.lot.wafers, "wafer")} with a defect pattern</span></a>` : ""}
      ${d.wafer ? html`<button type="button" data-wafer="${d.wafer.wafer_id}"><strong>Wafer ${d.wafer.wafer_id}</strong><span>${typeName(d.wafer.answer)}, ${d.wafer.lot}</span></button>` : ""}
      ${d.lot || d.wafer ? "" : html`<p>No wafer or lot has this number here. Only the lots of the test are in the dashboard.</p>`}`);
    found.hidden = false;
    return [...found.querySelectorAll("a, button")];
  };
  field.addEventListener("input", () => { clearTimeout(wait); wait = setTimeout(look, 180); });
  form.addEventListener("submit", async (e) => { e.preventDefault(); clearTimeout(wait); (await look())[0]?.click(); });
  found.addEventListener("click", (e) => {
    const b = e.target.closest("a, button");
    if (!b) return;
    close();
    field.value = "";
    field.blur();
    if (b.dataset.wafer) openWafer(b.dataset.wafer);
  });
  form.addEventListener("keydown", (e) => {
    if (e.key === "Escape") close();
    if (e.key === "Tab") setTimeout(() => { if (!form.contains(document.activeElement)) close(); });
  });
  document.addEventListener("pointerdown", (e) => { if (!form.contains(e.target)) close(); });
}
