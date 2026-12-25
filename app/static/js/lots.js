import { api } from "./source.js";
import { arrowKeys, chartMarks, CLASSES, count, csv, fold, html, isPhone, keepFolds, lotRows, percent, put, saveFile, some, toast, typeName } from "./core.js";
import { findBox } from "./find.js";
import { worstFirst } from "./overview.js";

const SHOW = {
  unusual: ["Above the limit", (l) => l.unusual], full: ["A defect on every wafer", (l) => l.defects === l.wafers],
  shared: ["The same places fail", (l) => l.shared], change: ["A change inside the lot", (l) => l.change_after != null],
  check: ["With wafers to check", (l) => l.needs_check > 0], all: ["All lots", () => true],
};
const ORDER = { check: ", the most wafers to check first", shared: ", the most shared places first" };
const EXPLAIN = {
  shared: "In these lots, the same die places fail on most of the wafers. So the wafers probably share one problem. The number of places is higher than in 19 of 20 normal lots. So some lots inside the limit are here too, and for them it means less.",
};

export default async function lots(room, query, { go, mind }) {
  const f = { show: Object.hasOwn(SHOW, query.get("show")) ? query.get("show") : "unusual", pattern: query.get("pattern") ?? "", smallest: Number(query.get("smallest")) || 10 };
  const [d, q] = await Promise.all([api(`lots?smallest=${f.smallest}`), api("quality")]), luck = q.lot_change;
  EXPLAIN.change = `In these lots, the defects start or stop at one place in the lot. If the wafers of every lot are mixed at random, about ${Math.max(1, Math.round(luck.by_luck))} such lot comes by luck. In the real order there are ${luck.lots}. Open a lot to see the place.`;
  const unusual = d.lots.filter(SHOW.unusual[1]).length, full = d.lots.filter(SHOW.full[1]).length;
  const inside = d.lots.filter((l) => !l.unusual), sum = (k) => inside.reduce((s, l) => s + l[k], 0), calm = sum("wafers") ? sum("defects") / sum("wafers") : d.average;
  const limit25 = Math.min(1, d.average + 3 * Math.sqrt(d.average * (1 - d.average) / 25));
  const list = worstFirst(d.lots.filter((l) => SHOW[f.show][1](l) && (!f.pattern || l.top_type === f.pattern)));
  if (f.show === "check") list.sort((a, b) => b.needs_check - a.needs_check);
  if (f.show === "shared") list.sort((a, b) => b.same_places - a.same_places);
  const pick = (name, options) => html`<select name="${name}">${options.map(([v, t]) => html`<option value="${v}" ${String(v) === String(f[name]) ? html`selected` : ""}>${t}</option>`)}</select>`;
  put(room, html`
    <div class="find-here phone"></div>
    <p class="lead wide">A lot is a group of up to 25 wafers that are made together. If one lot has many more defects than the others, something special may have happened to it.</p>
    ${d.lots.length ? html`
    <section class="card"><h2>${count(unusual)} of ${some(d.lots.length, "lot")} are above their limit</h2>
      <p>The bar shows how many wafers of the lot have a defect pattern. The black line is the limit. In ${some(full, "lot")}, every wafer has one.</p>
      <form class="filters"><label>Show${pick("show", Object.entries(SHOW).map(([k, v]) => [k, v[0]]))}</label><label>Pattern${pick("pattern", [["", "All"], ...CLASSES.slice(1).map((c) => [c, typeName(c)])])}</label><label>Size of the lot${pick("smallest", [5, 10, 15, 20, 25].map((n) => [n, n === 25 ? "25 wafers" : `${n} or more`]))}</label></form>
      <p class="soft small" role="status">${some(list.length, "lot")}${ORDER[f.show] ?? ", the largest share first"}</p>${EXPLAIN[f.show] ? html`<p class="soft">${EXPLAIN[f.show]}</p>` : ""}
      <div id="rows"></div>
      <div class="buttons after"><button id="all">Show more</button><button id="csv">Save the list (CSV)</button><button id="print" class="wide">Print the list</button></div></section>
    ${fold("chart", "Chart of all lots (p-chart)", html`
      <p class="soft">Each point is one lot: the share of its wafers with a defect pattern. The average is ${percent(d.average)}. A point above the stepped line is unusual. Small lots have a higher limit.</p>
      <div class="key"><span><svg width="14" height="14" aria-hidden="true"><circle cx="7" cy="7" r="4" fill="#52636c"/></svg>Inside the limit</span><span><svg width="14" height="14" aria-hidden="true"><path d="M7 1l6 11H1z" fill="#c9400b"/></svg>Above the limit</span><span><i style="background:#17242b;height:2px"></i>Limit</span><span><svg width="18" height="14" aria-hidden="true"><path d="M0 7h18" stroke="#52636c" stroke-width="1.5" stroke-dasharray="5 3"/></svg>Average</span></div>
      <div id="chart"></div><p class="chart-line" id="line"></p>
      <div class="more"><button id="before">Previous lots</button><span class="soft" id="where" role="status"></span><button id="after">Next lots</button></div>`)}
    ${fold("care", "What should I know about these numbers?", html`<ul class="notes">
      <li>All wafers of a lot count here, also wafers without an expert label. For them, nobody can say if the answer of the model is right.</li>
      <li>The order in the chart is the number of the lot. The dataset has no dates, so this is not a trend over time.</li>
      <li>The limit is the average plus 3 sigma (3 steps of normal luck). For 25 wafers it is ${percent(limit25, 0)}. The formula assumes that one bad wafer says nothing about the next one. In a real lot, one problem often hits many wafers, so many more lots are above the limit than luck can explain. Use it to sort the lots, not as an alarm.</li>
      <li>The unusual lots are part of the average too. Without them the average is ${percent(calm)}, and ${count(d.lots.filter((l) => l.rate > calm + 3 * Math.sqrt(calm * (1 - calm) / l.wafers)).length)} lots are above the limit.</li>
      <li>${some(d.repeats, "lot number")} ${d.repeats === 1 ? "is" : "are"} not in the list, because the same wafers are already in it under another number. Maybe these wafers were tested again.</li>
      <li>Use the list to decide where to look first. It does not say what the cause is.</li>
      ${d.small_lots ? html`<li>${some(d.small_lots, "smaller lot")} ${d.small_lots === 1 ? "is" : "are"} not shown.</li>` : ""}</ul>`, false)}`
    : html`<div class="card message"><h2>No lot is that large</h2><p>Choose a smaller number of wafers.</p></div>`}`);
  room.querySelector("form.filters")?.addEventListener("change", (e) => {
    const v = Object.fromEntries(new FormData(e.currentTarget));
    if (v.show === "unusual") delete v.show;
    if (v.smallest === "10") delete v.smallest;
    go("lots", v);
  });
  findBox(room.querySelector(".find-here"));
  if (!d.lots.length) return undefined;

  const box = room.querySelector("#rows"), all = room.querySelector("#all"), step = 10;
  let shown = mind.get("shown", step);
  const fill = () => {
    put(box, list.length ? lotRows(list.slice(0, shown)) : html`<p>No lot fits. Try another choice.</p>`);
    all.hidden = shown >= list.length;
  };
  fill();
  all.addEventListener("click", () => { const at = shown; shown += step * 2; mind.set("shown", shown); fill(); box.querySelectorAll("a")[at]?.focus({ preventScroll: true }); });
  room.querySelector("#csv").addEventListener("click", () => saveFile("lots.csv", csv(["lot", "wafers", "with_a_defect_pattern", "share", "limit", "above_the_limit", "most_common_pattern", "dies_failed", "need_a_check", "same_places_fail", "change_after_place"],
    list.map((l) => [l.lot, l.wafers, l.defects, l.rate.toFixed(4), l.upper.toFixed(4), l.unusual ? "yes" : "no", l.top_type, l.fail_rate.toFixed(4), l.needs_check, l.same_places, l.change_after]))).catch((e) => toast(e.message)));
  room.querySelector("#print").addEventListener("click", () => { const before = shown; shown = list.length; fill(); print(); shown = before; fill(); });

  return () => {
    keepFolds(room, mind);
    const area = room.querySelector("#chart"), line = room.querySelector("#line");
    let first = mind.get("first", null), window = 60; // window: lots in the chart at one time
    const draw = () => {
      if (!area.clientWidth) return;      // the chart is folded
      window = area.clientWidth < 560 ? 12 : 60;
      first ??= busiest(d.lots, window);
      const part = d.lots.slice(first, first + window);
      put(area, chart(part, d.average, area.clientWidth));
      put(line, "");
      arrowKeys(area, "[data-lot]");
      room.querySelector("#where").textContent = `${part[0].lot} to ${part.at(-1).lot}`;
      room.querySelector("#before").disabled = first === 0;
      room.querySelector("#after").disabled = first + window >= d.lots.length;
    };
    const move = (to) => { first = Math.max(0, Math.min(to, d.lots.length - window)); mind.set("first", first); draw(); };
    room.querySelector("#before").addEventListener("click", () => move(first - window));
    room.querySelector("#after").addEventListener("click", () => move(first + window));
    const open = (mark) => go("lot", { name: mark.dataset.lot });
    chartMarks(area, line, "[data-lot]", open, (m) => `Open ${m.dataset.lot}`);
    area.addEventListener("keydown", (e) => { const m = e.key === "Enter" && e.target.closest("[data-lot]"); if (m) open(m); });
    draw();
    return draw;
  };
}

/** Start the chart where most lots are above the limit, so the interesting part is on the screen first. */
function busiest(lots, window) {
  let sum = lots.slice(0, window).filter((l) => l.unusual).length, top = sum, at = 0;
  for (let i = window; i < lots.length; i++) {
    sum += lots[i].unusual - lots[i - window].unusual;
    if (sum > top) { top = sum; at = i - window + 1; }
  }
  return at;
}

function chart(list, average, width) {
  const W = Math.max(300, width), H = 300, left = 44, right = 12, top = 16, bottom = 28;
  const step = (W - left - right) / list.length;
  const y = (v) => top + (H - top - bottom) * (1 - v);
  const limit = list.map((l, i) => `${i ? "L" : "M"}${(left + i * step).toFixed(1)} ${y(l.upper).toFixed(1)}h${step.toFixed(1)}`).join("");
  const every = Math.ceil(list.length / (W < 560 ? 3 : 8));
  return html`<svg class="chart" viewBox="0 0 ${W} ${H}" role="group" aria-label="p-chart of the share of wafers with a defect for each lot">
    ${[0, 0.25, 0.5, 0.75, 1].map((v) => html`<line x1="${left}" x2="${W - right}" y1="${y(v)}" y2="${y(v)}" stroke="#d5dde1"/><text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${v * 100}%</text>`)}
    <line x1="${left}" x2="${W - right}" y1="${y(average)}" y2="${y(average)}" stroke="#52636c" stroke-width="1.5" stroke-dasharray="6 4"/>
    <path d="${limit}" fill="none" stroke="#17242b" stroke-width="2"/>
    ${list.map((l, i) => {
      const x = left + (i + 0.5) * step, cy = y(l.rate);
      return html`<g data-lot="${l.lot}" role="link" aria-label="${l.lot}: ${l.defects} of ${l.wafers} wafers, ${percent(l.rate, 0)}, limit ${percent(l.upper, 0)}${l.unusual ? ", above the limit" : ""}" data-tip="${l.lot}: ${l.defects} of ${l.wafers} wafers with a defect pattern (${percent(l.rate, 0)})\nLimit ${percent(l.upper, 0)}${l.unusual ? ", above the limit" : ""}">
        <rect class="hit" x="${x - step / 2}" y="${top}" width="${step}" height="${H - top - bottom}"/>
        ${l.unusual ? html`<path d="M${x} ${cy - 6}l6 11h-12z" fill="#c9400b" stroke="#fff"/>` : html`<circle cx="${x}" cy="${cy}" r="4" fill="#52636c" stroke="#fff"/>`}</g>`;
    })}
    ${list.map((l, i) => (i % every === 0 ? html`<text x="${left + (i + 0.5) * step}" y="${H - 8}" text-anchor="${i ? "middle" : "start"}">${l.lot}</text>` : ""))}</svg>`;
}
