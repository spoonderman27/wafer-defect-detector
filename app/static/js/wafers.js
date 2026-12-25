import { api } from "./source.js";
import { CLASSES, count, drawAll, html, isPhone, put, saveFile, some, tiles, toast, typeName } from "./core.js";
import { findBox } from "./find.js";

const EMPTY = { answer: "", label: "", lot: "", result: "", check: "", low: "0", high: "1", sort: "unsure" };
const TYPES = [["", "All"], ["any-defect", "Any defect"], ...CLASSES.map((c) => [c, typeName(c)])];
const CHOICES = {     // name in the address: [name of the field, choices, short name]
  answer: ["Answer of the model", TYPES, "Answer"], label: ["Label in the dataset", TYPES, "Label"],
  result: ["Result", [["", "All"], ["right", "Same as label"], ["wrong", "Different from label"]], "Result"],
  check: ["Human check", [["", "All"], ["yes", "Needs a check"], ["no", "Sure enough"]], "Check"],
  confidence: ["Confidence", [["0,1", "Any"], ["0,0.6", "Below 60%"], ["0.6,0.8", "60 to 80%"], ["0.8,0.95", "80 to 95%"], ["0.95,1", "Above 95%"]], "Confidence"],
};
const ORDER = [["unsure", "Most unsure first"], ["sure", "Most sure first"], ["fails", "Most failed dies first"], ["id", "Wafer number"]];

export default async function wafers(room, query, { go, mind }) {
  const f = { ...EMPTY };
  for (const k of Object.keys(f)) if (query.get(k)) f[k] = query.get(k);
  const ask = (page) => api(`wafers?${new URLSearchParams({ ...f, page })}`);
  const depth = mind.get("pages", 1);
  const parts = await Promise.all(Array.from({ length: depth }, (_, i) => ask(i + 1)));
  const d = { ...parts[0], items: parts.flatMap((p) => p.items) };
  const now = { ...f, confidence: `${f.low},${f.high}` };
  const pick = (name, list) => html`<select name="${name}">${list.map(([v, t]) => html`<option value="${v}" ${v === now[name] ? html`selected` : ""}>${t}</option>`)}</select>`;
  // One small button for each filter that is on. A click takes this filter away.
  const on = Object.entries(CHOICES).filter(([k, [, list]]) => now[k] !== list[0][0]).map(([k, [, list, name]]) => [k, `${name}: ${list.find(([v]) => v === now[k])?.[1] ?? now[k]}`]);
  if (f.lot) on.push(["lot", `Lot: ${f.lot}`]);
  put(room, html`
    <div class="find-here phone"></div>
    <p class="lead wide">Every wafer of the test with the answer of the model. Click one to see it large, with the confidence and where the model looked.</p>
    <details class="card filter-box" ${isPhone() && !mind.get("filters", false) ? "" : html`open`}><summary>Filter${on.length ? ` (${on.length})` : ""}</summary>
      <form class="filters">${Object.entries(CHOICES).map(([k, [name, list]]) => html`<label>${name}${pick(k, list)}</label>`)}
        <label>Lot number<input type="search" name="lot" value="${f.lot}" inputmode="numeric" placeholder="for example 45634" autocomplete="off"></label></form></details>
    ${on.length ? html`<p class="chips">${on.map(([k, text]) => html`<button data-off="${k}" aria-label="Take away the filter ${text}">${text} <span aria-hidden="true">✕</span></button>`)}${on.length > 1 ? html`<button class="plain" data-off="all">Clear all</button>` : ""}</p>` : ""}
    <div class="status"><p role="status"><strong>${some(d.total, "wafer")}</strong></p><label class="order">Order ${pick("sort", ORDER)}</label><button id="csv" ${d.total ? "" : html`disabled`}>Save as CSV</button></div>
    <div id="list">${d.total ? tiles(d.items) : html`<div class="card message"><h2>No wafer fits these filters</h2><p>Try fewer filters, or check the lot number. Only wafers of the test are here.</p><button class="main" data-off="all">Clear all filters</button></div>`}</div>
    <div class="more" id="more"></div>`);

  const form = room.querySelector("form.filters"), box = room.querySelector(".filter-box"), sort = room.querySelector("[name=sort]");
  box.addEventListener("toggle", () => mind.set("filters", box.open));
  const send = (v) => {
    if (v.confidence) [v.low, v.high] = v.confidence.split(",");
    delete v.confidence;
    for (const k of Object.keys(EMPTY)) if (v[k] === EMPTY[k]) delete v[k];
    go("wafers", v);
  };
  const values = () => ({ ...Object.fromEntries(new FormData(form)), sort: sort.value });
  form.addEventListener("change", () => send(values()));
  form.addEventListener("submit", (e) => { e.preventDefault(); send(values()); });
  sort.addEventListener("change", () => send(values()));
  room.addEventListener("click", (e) => {
    const k = e.target.closest("[data-off]")?.dataset.off;
    if (k === "all") go("wafers", { sort: f.sort === EMPTY.sort ? "" : f.sort });
    else if (k) send({ ...values(), [k]: k === "confidence" ? "0,1" : "" });
  });
  room.querySelector("#csv").addEventListener("click", async (e) => {
    e.target.disabled = true;
    try { await saveFile("wafers.csv", await api(`wafers.csv?${new URLSearchParams(f)}`)); } catch (err) { toast(err.message); }
    e.target.disabled = false;
  });

  let page = depth, items = d.items;
  const list = room.querySelector("#list"), more = room.querySelector("#more");
  const foot = () => put(more, page < d.pages ? html`<span class="soft">Showing ${count(items.length)} of ${count(d.total)}</span><button id="next">Show more</button>` : "");
  more.addEventListener("click", async (e) => {
    if (e.target.id !== "next") return;
    e.target.disabled = true;
    try {
      const next = await ask(page + 1);
      page += 1;
      mind.set("pages", page);
      const first = items.length;
      items = items.concat(next.items);
      put(list, tiles(items));
      drawAll(list, items);
      foot();
      list.querySelectorAll("[data-open]")[first]?.focus({ preventScroll: true });
    } catch (err) {
      put(more, html`<span role="alert">${err.message}</span><button id="next">Try again</button>`);
    }
  });
  return () => {
    findBox(room.querySelector(".find-here"));
    drawAll(list, items);
    foot();
    return () => drawAll(list, items);
  };
}
