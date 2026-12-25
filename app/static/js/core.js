// Small helpers that all pages share.
export const CLASSES = ["none", "Center", "Donut", "Edge-Loc", "Edge-Ring", "Loc", "Near-full", "Random", "Scratch"];
const PASS = "#c9d3d8", FAIL = "#c9400b", INK = "#17242b";
export const isPhone = () => matchMedia("(max-width: 899px), (max-height: 500px) and (pointer: coarse)").matches;

export const percent = (v, digits = 1) => `${(v * 100).toFixed(digits)}%`;
// Confidence: 99.97% is shown as 99.9%, because the model is never 100% sure.
export const sure = (v, digits = 1) => percent(Math.min(v, digits ? 0.999 : 0.99), digits);
export const count = (v) => Number(v).toLocaleString("en-US");
export const some = (n, one, many = `${one}s`) => `${count(n)} ${n === 1 ? one : many}`;
export const typeName = (c) => (c === "none" ? "No pattern" : c === "two patterns" ? "Two patterns" : c === "not sure" ? "Not sure" : c);
export const lotNumber = (lot) => lot.slice(3);
export const day = (iso) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

const ESCAPE = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const escape = (s) => String(s).replace(/[&<>"']/g, (c) => ESCAPE[c]);
class Html { constructor(text) { this.text = text; } }
const flat = (v) => (Array.isArray(v) ? v.map(flat).join("") : v instanceof Html ? v.text : v == null || v === false ? "" : escape(v));

/** Template for page text. Every value is made safe, except parts that were made with html`` themselves. */
export function html(strings, ...values) {
  return new Html(strings.reduce((out, s, i) => out + s + (i < values.length ? flat(values[i]) : ""), ""));
}
export function put(node, content) { node.innerHTML = flat(content); return node; }

/** A short message at the bottom of the screen. */
let quiet;
export function toast(text, time = Math.max(2600, text.length * 60)) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.classList.add("on");
  clearTimeout(quiet);
  quiet = setTimeout(() => box.classList.remove("on"), time);
}

/** Small memory of a page for this visit, so that Back shows the same rows and open parts again. */
export function memory(travel, name = location.hash) {
  const key = `wafer ${name}`;
  let data = {};
  if (travel) { try { data = JSON.parse(sessionStorage.getItem(key)) ?? {}; } catch { /* nothing was saved */ } }
  return { get: (name, start) => data[name] ?? start,
           set: (name, value) => { data[name] = value; try { sessionStorage.setItem(key, JSON.stringify(data)); } catch { /* no room */ } } };
}

/** Save text as a file. A phone shows its share window, a computer downloads the file. */
export async function saveFile(name, text) {
  const file = new File([text], name, { type: "text/csv" });
  if (isPhone() && navigator.canShare?.({ files: [file] })) {
    try { await navigator.share({ files: [file] }); } catch (e) { if (e.name !== "AbortError") throw e; }
    return;
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  toast(`${name} is saved in the folder for downloads.`);
}
/** A CSV file for Excel. A text that starts like a formula gets a ' in front, so that Excel shows it and does not run it. */
export function csv(columns, rows) {
  const cell = (v) => {
    const s = v == null ? "" : typeof v === "string" && /^[=+\-@\t\r]/.test(v) ? `'${v}` : String(v);
    return /[",\r\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
  };
  return `\ufeff${[columns, ...rows].map((r) => r.map(cell).join(",")).join("\r\n")}\r\n`;
}
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {     // the clipboard needs https or this computer; the old way also works in the home Wi-Fi
    const box = document.createElement("textarea");
    box.value = text;
    box.style.position = "fixed";
    (document.querySelector("dialog[open]") ?? document.body).append(box);
    box.select();
    const done = document.execCommand("copy");
    box.remove();
    if (!done) { toast("The text could not be copied."); return; }
  }
  toast("The text is copied.");
}

// ---- Wafer maps ----
export function unpack(text) { return Uint8Array.from(atob(text), (c) => c.charCodeAt(0)); }
export function pack(cells) {
  let s = "";
  for (let i = 0; i < cells.length; i += 8192) s += String.fromCharCode(...cells.subarray(i, i + 8192));
  return btoa(s);
}

function paint(canvas, rows, cols, colour, after) {
  const side = Math.round((canvas.clientWidth || 160) * Math.min(window.devicePixelRatio || 1, 2));
  canvas.width = canvas.height = side;
  const g = canvas.getContext("2d"), w = side / cols, h = side / rows, gap = Math.min(w, h) >= 7 ? 1 : 0;
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const fill = colour(r * cols + c, r, c);
      if (!fill) continue;
      const x = Math.floor(c * w), y = Math.floor(r * h);
      g.fillStyle = fill;
      g.fillRect(x, y, Math.max(1, Math.floor((c + 1) * w) - x - gap), Math.max(1, Math.floor((r + 1) * h) - y - gap));
      after?.(g, r * cols + c, (c + 0.5) * w, (r + 0.5) * h, Math.min(w, h));
    }
  }
}

/** Draw a wafer. cells has one number for each die position: 0 outside, 1 good, 2 failed. */
export function drawMap(canvas, { cells, rows, cols }, heat = null) {
  if (!heat) { paint(canvas, rows, cols, (i) => (cells[i] === 2 ? FAIL : cells[i] ? PASS : null)); return; }
  paint(canvas, rows, cols, (i, r, c) => (cells[i] ? mix([233, 238, 241], [31, 111, 159], smooth(heat, (r + 0.5) / rows, (c + 0.5) / cols)) : null),
    (g, i, x, y, size) => { if (cells[i] === 2) { const s = Math.max(1, size * 0.36); g.fillStyle = INK; g.fillRect(x - s / 2, y - s / 2, s, s); } });
}

/** Many wafers on top of each other. share: how many of the wafers fail at each place, 0 to 1, or -1 where no die is. */
export function drawStack(canvas, { share, rows, cols }) {
  paint(canvas, rows, cols, (i) => (share[i] < 0 ? null : mix([226, 232, 235], [150, 35, 0], share[i])));
}

const mix = (a, b, t) => `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join(" ")})`;
function smooth(heat, y, x) {      // value between the four nearest points of the small heat grid
  const n = heat.length, m = heat[0].length;
  const fy = Math.min(Math.max(y * n - 0.5, 0), n - 1), fx = Math.min(Math.max(x * m - 0.5, 0), m - 1);
  const y0 = Math.floor(fy), x0 = Math.floor(fx), y1 = Math.min(y0 + 1, n - 1), x1 = Math.min(x0 + 1, m - 1);
  const a = heat[y0][x0] + (heat[y0][x1] - heat[y0][x0]) * (fx - x0), b = heat[y1][x0] + (heat[y1][x1] - heat[y1][x0]) * (fx - x0);
  return Math.min(1, Math.max(0, a + (b - a) * (fy - y0)));
}

// Small picture of each pattern. The name is always next to it.
const SHAPES = {
  none: '<circle cx="8" cy="9" r="1"/><circle cx="16" cy="14" r="1"/><circle cx="10" cy="17" r="1"/>',
  Center: '<circle cx="12" cy="12" r="4"/>',
  Donut: '<path fill-rule="evenodd" d="M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14m0 4a3 3 0 1 1 0 6 3 3 0 0 1 0-6"/>',
  "Edge-Loc": '<path d="M12 1a11 11 0 0 1 9.5 5.5L17 9a6 6 0 0 0-5-3z"/>',
  "Edge-Ring": '<path fill-rule="evenodd" d="M12 1a11 11 0 1 0 0 22 11 11 0 0 0 0-22m0 3a8 8 0 1 1 0 16 8 8 0 0 1 0-16"/>',
  Loc: '<circle cx="15.5" cy="15" r="3"/>',
  "Near-full": '<circle cx="12" cy="12" r="11"/><g fill="#c9d3d8"><circle cx="8" cy="8" r="1.3"/><circle cx="15" cy="14" r="1.3"/></g>',
  Random: '<g><circle cx="7" cy="7" r="1.5"/><circle cx="12" cy="5" r="1.5"/><circle cx="17" cy="8" r="1.5"/><circle cx="5" cy="13" r="1.5"/><circle cx="11" cy="11" r="1.5"/><circle cx="16" cy="13" r="1.5"/><circle cx="8" cy="17" r="1.5"/><circle cx="14" cy="18" r="1.5"/></g>',
  Scratch: '<path d="m6 16 1.5 2C12 16 16 12 18.5 7L17 6c-2.5 4.500-6 8-11 10"/>',
};
export const icon = (c) => new Html(`<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="${PASS}"/><g fill="${FAIL}">${SHAPES[c] ?? ""}</g></svg>`);
export const type = (c) => html`<span class="type">${icon(c)}${typeName(c)}</span>`;

export function state(w) {
  const label = !w.label ? html`<span class="state"><b aria-hidden="true">–</b>No label</span>`
    : w.is_right ? html`<span class="state"><b aria-hidden="true">✓</b>Same as label</span>`
    : html`<span class="state"><b aria-hidden="true">✕</b>Label: ${typeName(w.label)}</span>`;
  return html`${label}${w.needs_check ? html`<span class="state"><b aria-hidden="true">?</b>Needs a check</span>` : ""}`;
}

/** Sorted by size, or in a fixed order, so that the rows do not jump while somebody draws. */
export function bars(probabilities, fixed = false) {
  const list = Object.entries(probabilities);
  if (!fixed) list.sort((a, b) => b[1] - a[1]);
  const top = Math.max(...list.map(([, p]) => p));
  return html`<ul class="bars">${list.map(([c, p]) => html`<li class="${p === top ? "first" : ""}">
    <span>${typeName(c)}</span><span class="track"><span class="fill" style="width:${(p * 100).toFixed(1)}%"></span></span>
    <output>${sure(p)}</output></li>`)}</ul>`;
}

/** One line for each lot: pattern, name, bar with its limit, number of wafers. */
export const lotRows = (lots) => html`<ul class="rows lots">${lots.map((l) => html`<li><a href="#/lot?name=${l.lot}">
  <span class="type">${icon(l.top_type)}<span class="wide">${typeName(l.top_type)}</span></span><span class="name">${l.lot}</span>
  <span class="track"><i style="width:${(l.rate * 100).toFixed(1)}%"></i><em style="left:${(l.upper * 100).toFixed(1)}%"></em></span>
  <span class="number">${l.defects} of ${l.wafers}<span class="sr"> wafers have a defect pattern, the limit is ${percent(l.upper, 0)}.</span><span class="small soft">${percent(l.fail_rate, 0)}<span class="wide"> of dies</span> failed</span></span></a></li>`)}</ul>`;

/** A part that can be folded. On a phone it starts closed. */
export const fold = (name, title, content, open = !isPhone()) => html`<details class="card fold" data-fold="${name}" ${open ? html`open` : ""}><summary><h2>${title}</h2></summary><div class="inside">${content}</div></details>`;
export function keepFolds(room, mind) {
  const all = [...room.querySelectorAll("[data-fold]")];
  all.forEach((d) => {
    const saved = mind.get(`fold ${d.dataset.fold}`);
    if (saved != null) d.open = saved;
    d.addEventListener("toggle", () => mind.set(`fold ${d.dataset.fold}`, d.open));
  });
}

/** One Tab stop for a whole chart or table. The arrow keys go from mark to mark. columns: marks in one row. */
export function arrowKeys(box, selector, columns = 1) {
  const marks = [...box.querySelectorAll(selector)];
  const start = marks.find((m) => !m.disabled);
  marks.forEach((m) => m.setAttribute("tabindex", m === start ? 0 : -1));
  box.onkeydown = (e) => {
    const i = marks.indexOf(e.target.closest(selector));
    const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -columns, ArrowDown: columns }[e.key];
    if (i < 0 || !step) return;
    e.preventDefault();
    let to = i + step;
    while (marks[to]?.disabled) to += step;
    const next = marks[to];
    if (!next) return;
    marks[i].setAttribute("tabindex", -1);
    next.setAttribute("tabindex", 0);
    next.focus();
  };
}

// ---- Tooltip for the mouse and the keyboard: put data-tip="text" on any mark ----
const tip = document.getElementById("tip");
export let touch = false;       // was the last thing on the screen a finger?
document.addEventListener("pointerdown", (e) => { touch = e.pointerType === "touch"; if (touch) tip.hidden = true; }, true);
function showTip(target, x, y) {
  tip.textContent = target.dataset.tip;
  tip.hidden = false;
  const box = tip.getBoundingClientRect();
  tip.style.left = `${Math.max(8, Math.min(x + 12, innerWidth - box.width - 8))}px`;
  tip.style.top = `${y + 16 + box.height > innerHeight ? y - box.height - 12 : y + 16}px`;
}
document.addEventListener("pointermove", (e) => {
  const t = e.pointerType === "touch" ? null : e.target.closest?.("[data-tip]");
  if (t) showTip(t, e.clientX, e.clientY); else tip.hidden = true;
});
document.addEventListener("focusin", (e) => {
  const t = touch ? null : e.target.closest?.("[data-tip]");
  if (!t) { tip.hidden = true; return; }
  const b = t.getBoundingClientRect();
  showTip(t, b.left + b.width / 2, b.bottom - 8);
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") tip.hidden = true; });

/** Marks of a chart. A click opens the mark. With a finger, the first tap shows the numbers under the chart, with a button to open it. */
export function chartMarks(box, line, selector, open, word) {
  let chosen = null;
  box.onclick = (e) => {
    const mark = e.target.closest(selector);
    if (!mark) return;
    if (!touch) { open(mark); return; }
    box.querySelectorAll(".chosen").forEach((m) => m.classList.remove("chosen"));
    mark.classList.add("chosen");
    chosen = mark;
    put(line, html`<span>${mark.dataset.tip}</span><button>${word(mark)}</button>`);
  };
  line.onclick = (e) => { if (e.target.closest("button")) open(chosen); };
}

export function drawAll(root, items) {
  root.querySelectorAll("canvas[data-i]").forEach((c) => {
    const it = items[c.dataset.i];
    drawMap(c, { ...it, cells: unpack(it.cells) });
  });
}

export function tiles(items) {
  return html`<ul class="gallery">${items.map((w, i) => html`<li><button class="tile" data-open="${w.wafer_id}">
    <canvas class="map" data-i="${i}" role="img" aria-label="Wafer map"></canvas>
    <strong>${typeName(w.answer)}</strong><span class="number">${sure(w.confidence, 0)} confident</span>${state(w)}<span class="small number">Wafer ${w.wafer_id}, ${w.lot}</span></button></li>`)}</ul>`;
}
