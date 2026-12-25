// The iPhone app: all answers come from the phone. api() gives the same answers as app/main.py on the computer.
// A test asks both the same questions, so change them together. scripts/13_phone_app.py writes the data file.
import { CLASSES, csv, pack } from "./core.js";

const PAGE = 48, PRACTICE = 10, SAMPLE = 50, AGAIN = 20, ENOUGH = 10;
const DECISIONS = [...CLASSES, "two patterns", "not sure"];
const NO_LABEL = 255;
const file = (path) => new URL(path, document.baseURI).href;

// ---- Keep the app in the phone ----
// sw.js saves all files. It tells how far it is, and the page shows it.
const line = document.createElement("div");
line.className = "saving";
line.setAttribute("role", "status");
/** Show a short text above the bar at the bottom. With a button, it stays until somebody taps it. */
function tell(text, button, action) {
  line.replaceChildren(text);
  if (button) {
    const b = document.createElement("button");
    b.textContent = button;
    b.addEventListener("click", () => { line.remove(); action?.(); });
    line.append(b);
  }
  if (text) document.body.append(line); else line.remove();
}
let failed = false;
const saved = (async () => {
  const keeper = navigator.serviceWorker;
  if (!keeper) return false;
  if (keeper.controller) keeper.addEventListener("controllerchange", () => tell("A new version of the app is saved.", "Open it", () => location.reload()));
  keeper.addEventListener("message", ({ data }) => failed || tell(data.done < data.total ? `Saving the app on this device: ${Math.round(data.done / data.total * 100)}%` : ""));
  const place = await keeper.register("sw.js", { updateViaCache: "none" });
  navigator.storage?.persist?.();
  if (place.active) return true;
  const worker = place.installing ?? place.waiting;
  return new Promise((done) => {
    worker.addEventListener("statechange", () => { if (["activated", "redundant"].includes(worker.state)) { tell(""); done(worker.state === "activated"); } });
  });
})().catch(() => false);

// If it could not be saved, say so. On an iPhone in Safari: say once how to make it an app.
saved.then((ok) => {
  if (!ok) {
    failed = true;
    const why = navigator.serviceWorker ? ["The app is not saved on this device yet, so it still needs internet.", "Try again", () => location.reload()] : ["This browser cannot save the app, so it needs internet.", "OK"];
    tell(...why);
    return;
  }
  const app = navigator.standalone || matchMedia("(display-mode: standalone)").matches;
  if (app || navigator.standalone == null || saved_("wafer hint").seen) return;
  tell("To use it like an app: tap Share, then “Add to Home Screen”.", "OK", () => writeChecks((all) => { all.seen = 1; }, "wafer hint"));
});

// ---- Files ----
/** All data files are packed with gzip. A large one has several parts. */
async function open(paths) {
  const parts = await Promise.all(paths.map(async (path) => {
    const answer = await fetch(file(path)).catch(() => null);
    if (!answer?.ok) throw new Error("A file of the app is missing. Connect to the internet once and open the app again.");
    return answer.blob();
  }));
  return new Response(new Blob(parts).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
}

const TYPES = { u1: Uint8Array, u2: Uint16Array, u4: Uint32Array };
let data;
/** All wafers. If the file could not be loaded, the next question tries it again. */
const ready = () => (data ??= open(["data/wafers.bin"]).then(unpackAll).catch((e) => { data = null; throw e; }));
function unpackAll(buffer) {
  const size = new DataView(buffer).getUint32(0, true), d = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 4, size)));
  for (const [name, [type, from, length]] of Object.entries(d.arrays)) d[name] = new TYPES[type](buffer, from, length);
  // The maps and outlines have one bit for each die. Every one starts at a new byte.
  const starts = (n, bits) => { const s = new Uint32Array(n + 1); for (let i = 0; i < n; i++) s[i + 1] = s[i] + Math.ceil(bits(i) / 8); return s; };
  d.outlineStart = starts(d.outline_rows.length, (o) => d.outline_rows[o] * d.outline_cols[o]);
  d.mapStart = starts(d.id.length, (i) => d.outline_dies[d.outline[i]]);
  d.lots = d.lot_rows.map((r) => Object.fromEntries(d.lot_columns.map((c, i) => [c, r[i]])));
  d.at = new Map(Array.from(d.id, (id, i) => [id, i]));
  d.test = Array.from(d.id.keys()).filter((i) => d.label[i] !== NO_LABEL);
  return d;
}

const bit = (bytes, start, i) => (bytes[start + (i >> 3)] >> (7 - (i & 7))) & 1;
function cellsOf(d, i) {
  const o = d.outline[i], n = d.outline_rows[o] * d.outline_cols[o], cells = new Uint8Array(n);
  for (let k = 0, die = 0; k < n; k++) if (bit(d.outlines, d.outlineStart[o], k)) cells[k] = 1 + bit(d.maps, d.mapStart[i], die++);
  return cells;
}
const confidence = (d, i) => d.confidence[i] / 1e6;
const unsure = (d, i) => confidence(d, i) < d.settings.limits[d.answer[i] ? "defect" : "none"];
function fields(d, i, map = true) {
  const o = d.outline[i], dies = d.outline_dies[o], label = d.label[i];
  const w = { wafer_id: d.id[i], lot: d.lots[d.lot[i]].lot, place: d.place[i], rows: d.outline_rows[o], cols: d.outline_cols[o], dies, failed_dies: d.failed[i], fail_rate: d.failed[i] / dies,
              label: label === NO_LABEL ? null : CLASSES[label], answer: CLASSES[d.answer[i]], confidence: confidence(d, i),
              is_right: label === NO_LABEL ? null : +(label === d.answer[i]), needs_check: +unsure(d, i) };
  return map ? { ...w, cells: pack(cellsOf(d, i)) } : w;
}

// ---- The model ----
let model;
/** Starts the model once. If it runs in a worker, the page stays smooth. If this phone cannot do that, it runs in the page. */
function run(map) {
  model ??= saved.then(async () => {
    const { settings, model_parts } = await ready(), load = async () => {
      const [network, wasm] = await Promise.all([open(model_parts), open(["data/runtime.bin"])]);
      return { model: network, wasm, settings, runtime: file("static/lib/ort.wasm.min.mjs"), glue: file("static/lib/ort-wasm-simd-threaded.mjs") };
    };
    try { return await inWorker(load); } catch { return (await import("./engine.js")).start(await load()); }
  }).then(tested).catch((e) => { model = null; throw e; });
  return model.then((go) => go(map));
}
/** Some browsers calculated wrong numbers in the past. So the model must first give the saved answers for 5 wafers. */
async function tested(go) {
  const d = await ready();
  for (const i of d.test.filter((_, k) => k % 5000 === 0)) if (!(await isSame(d, go, i))) throw new Error("The model does not give the right answers in this browser, so it was stopped. The saved answers in the lists are not changed.");
  return go;
}
async function isSame(d, go, i) {
  const o = d.outline[i], a = await go({ rows: d.outline_rows[o], cols: d.outline_cols[o], cells: cellsOf(d, i) });
  return a.answer === CLASSES[d.answer[i]] && Math.abs(a.confidence - confidence(d, i)) < 0.01;
}
async function inWorker(load) {
  const worker = new Worker(file("static/js/worker.js"), { type: "module" }), open_ = new Map();
  await new Promise((yes, no) => {
    worker.onerror = () => no(new Error("no worker"));
    worker.onmessage = yes;
    setTimeout(no, 8000, new Error("no worker"));
  });
  worker.onerror = null;
  worker.onmessage = ({ data }) => { const [yes, no] = open_.get(data.id); open_.delete(data.id); if (data.error) no(new Error(data.error)); else yes(data.result); };
  let id = 0;
  const send = (message, move = []) => new Promise((yes, no) => { open_.set(++id, [yes, no]); worker.postMessage({ id, ...message }, move); });
  const files = await load();
  await send({ load: files }, [files.model, files.wasm]);
  return (map) => send({ map });
}
const EMPTY = { rows: 10, cols: 10, cells: new Uint8Array(100).fill(1) };
setTimeout(() => run(EMPTY).catch(() => {}), 600);     // so that the first wafer opens fast

// ---- Checks by a person: saved in the phone ----
const KEY = "wafer checks", SEEN = "wafer seen", SECOND = "wafer second round";
const readChecks = () => Object.values(saved_(KEY)).sort((a, b) => (a.checked_at < b.checked_at ? 1 : a.checked_at > b.checked_at ? -1 : b.wafer_id - a.wafer_id));
/** Some browsers do not allow any storage. Then everything else still works. */
function saved_(key) { try { return JSON.parse(localStorage.getItem(key)) ?? {}; } catch { return {}; } }
function writeChecks(change, key = KEY) {
  const all = saved_(key);
  change(all);
  try { localStorage.setItem(key, JSON.stringify(all)); } catch { throw new Error("This phone could not save it. Maybe there is no room left, or the browser does not allow it."); }
}

// ---- The questions ----
const fail = (text) => { throw new Error(text); };
const lotName = (text) => { const name = text.replace(/\s/g, "").toLowerCase(); return name.startsWith("lot") ? name : `lot${name}`; };
const upper = (p, n) => Math.min(1, p + 3 * Math.sqrt(p * (1 - p) / n));
const byId = (d) => (a, b) => d.id[a] - d.id[b];
const ORDER = {
  unsure: (d) => (a, b) => d.confidence[a] - d.confidence[b] || d.id[a] - d.id[b],
  sure: (d) => (a, b) => d.confidence[b] - d.confidence[a] || d.id[a] - d.id[b],
  fails: (d) => { const rate = (i) => d.failed[i] / d.outline_dies[d.outline[i]]; return (a, b) => rate(b) - rate(a) || d.id[a] - d.id[b]; },
  id: byId,
};

function filtered(d, q) {
  const get = (k, start = "") => q.get(k) ?? start, low = Number(get("low", 0)), high = Number(get("high", 1)), tests = [(i) => confidence(d, i) >= low && confidence(d, i) <= high];
  for (const [column, value] of [[d.answer, get("answer")], [d.label, get("label")]]) {
    if (value === "any-defect") tests.push((i) => column[i] > 0);
    else if (value) { const k = CLASSES.indexOf(value); if (k < 0) fail(`Unknown defect type: ${value}`); tests.push((i) => column[i] === k); }
  }
  if (get("lot").trim()) { const name = lotName(get("lot")); tests.push((i) => d.lots[d.lot[i]].lot === name); }
  if (get("result")) tests.push((i) => (d.label[i] === d.answer[i]) === (get("result") === "right"));
  if (get("check")) tests.push((i) => unsure(d, i) === (get("check") === "yes"));
  return d.test.filter((i) => tests.every((t) => t(i))).sort(ORDER[get("sort", "unsure")](d));
}

const LOT_FIELDS = ["lot", "wafers", "defects", "needs_check", "top_type", "same_places", "same_places_by_luck", "change_after", "fail_rate"];
function lotTable(d, smallest = ENOUGH) {
  const every = d.lots.filter((l) => !l.repeat_of), sum = (list, k) => list.reduce((s, l) => s + l[k], 0), base = every.filter((l) => l.wafers >= ENOUGH), p = sum(base, "defects") / sum(base, "wafers");
  let lots = every.map((l) => { const rate = l.defects / l.wafers, limit = upper(p, l.wafers); return { ...Object.fromEntries(LOT_FIELDS.map((k) => [k, l[k]])), rate, upper: limit, unusual: rate > limit || l.defects === l.wafers }; });
  const normal = lots.filter((l) => l.wafers >= ENOUGH && !l.unusual).map((l) => l.same_places).sort((a, b) => a - b), usual = normal[Math.trunc(0.95 * (normal.length - 1))];
  lots = lots.filter((l) => l.wafers >= smallest).map((l) => ({ ...l, shared: l.same_places > usual && l.same_places > 3 * l.same_places_by_luck }));
  return { average: p, wafers: sum(lots, "wafers"), usual_places: usual, lots: lots.sort((a, b) => a.lot.slice(3) - b.lot.slice(3)), small_lots: every.length - lots.length, repeats: d.lots.length - every.length };
}

const inLot = (d, name) => { const k = d.lots.findIndex((l) => l.lot === name); return Array.from(d.id.keys()).filter((i) => d.lot[i] === k).sort((a, b) => d.place[a] - d.place[b]); };
function find(d, id) { return d.at.get(Number(id)) ?? fail("This wafer is not in the lots of the test."); }
const mixed = (d, by, size) => (a, b) => d.id[a] * by % size - d.id[b] * by % size || d.id[a] - d.id[b];
const pickOne = (list) => list[Math.floor(Math.random() * list.length)];
const WAFER_COLUMNS = ["wafer_id", "lot", "place", "answer", "confidence", "needs_check", "label", "is_right", "dies", "failed_dies"];
const CHECK_COLUMNS = ["wafer_id", "lot", "place", "decision", "label", "model_answer", "model_confidence", "saw_answer", "second_decision", "note", "model_version", "checked_at"];
const table = (columns, rows) => csv(columns, rows.map((r) => columns.map((c) => r[c])));

function allChecks(d) {
  const second = saved_(SECOND), items = readChecks().map((c) => { const i = d.at.get(c.wafer_id), w = i == null ? {} : fields(d, i, false); return { ...c, lot: w.lot ?? null, place: w.place ?? null, label: w.label ?? null, second_decision: second[c.wafer_id]?.decision ?? null }; });
  const blind = items.filter((c) => !c.saw_answer), named = blind.filter((c) => CLASSES.includes(c.decision)), labelled = named.filter((c) => c.label), twice = blind.filter((c) => c.second_decision);
  return { items, blind: blind.length, named: named.length, same_as_model: named.filter((c) => c.decision === c.model_answer).length, with_label: labelled.length, same_as_label: labelled.filter((c) => c.decision === c.label).length,
    twice: twice.length, same_twice: twice.filter((c) => c.decision === c.second_decision).length };
}

const ROUTES = {
  about: (d) => ({ ...d.about, phone_app: true, address: null, code: null }),
  summary: (d) => d.summary, quality: (d) => d.quality, ideas: (d) => d.ideas,
  wafers: (d, q, id) => (id ? oneWafer(d, id) : page(d, q)),
  "wafers.csv": (d, q) => table(WAFER_COLUMNS, filtered(d, q).map((i) => fields(d, i, false))),
  find(d, q) {
    const m = q.get("text").replace(/\s/g, "").toLowerCase().match(/^(lot|wafer)?0*(\d{1,9})$/);
    if (!m) return { wafer: null, lot: null };
    const i = m[1] === "lot" ? null : d.at.get(Number(m[2])), l = m[1] === "wafer" ? null : d.lots.find((x) => x.lot === `lot${Number(m[2])}`);
    return { wafer: i == null ? null : { wafer_id: d.id[i], lot: d.lots[d.lot[i]].lot, answer: CLASSES[d.answer[i]] }, lot: l ? { lot: l.lot, wafers: l.wafers, defects: l.defects } : null };
  },
  random(d) {
    const k = Math.floor(Math.random() * CLASSES.length), { wafer_id, rows, cols, cells } = fields(d, pickOne(d.test.filter((i) => d.label[i] === k)));
    return { wafer_id, rows, cols, cells };
  },
  predict: (d, q, id, body) => run({ rows: body.rows, cols: body.cols, cells: Uint8Array.from(atob(body.cells), (c) => c.charCodeAt(0)) }),
  lots: (d, q, name) => (name ? oneLot(d, decodeURIComponent(name)) : lotTable(d, Number(q.get("smallest") ?? ENOUGH))),
  checks(d, q, id, body, method) {
    if (method === "POST") {
      const w = fields(d, find(d, body.wafer_id), false);
      if (!DECISIONS.includes(body.decision)) fail("Unknown decision.");
      const old = saved_(KEY)[w.wafer_id], checked_at = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 23);
      if (body.second) {
        if (!old) fail("This wafer has no first check.");
        writeChecks((all) => { all[w.wafer_id] = { decision: body.decision, checked_at }; }, SECOND);
        return { ...old, second_decision: body.decision };
      }
      const saw = old ? (old.decision === body.decision ? old.saw_answer : 1) : saved_(SEEN)[w.wafer_id] ? 1 : +Boolean(body.saw_answer);
      const row = { wafer_id: w.wafer_id, decision: body.decision, note: (body.note ?? "").trim(), saw_answer: saw, model_answer: w.answer, model_confidence: w.confidence,
                    model_version: d.about.version, checked_at };
      writeChecks((all) => { all[row.wafer_id] = row; });
      return row;
    }
    if (method === "DELETE") {
      writeChecks((all) => { if (!all[id]) fail("There is no saved check for this wafer."); delete all[id]; });
      writeChecks((all) => { delete all[id]; }, SECOND);
      writeChecks((all) => { all[id] = 1; }, SEEN);
      return { removed: Number(id) };
    }
    return allChecks(d);
  },
  seen(d, q, id) { try { writeChecks((all) => { all[id] = 1; }, SEEN); } catch { /* no storage: then no check can be saved too */ } return { seen: Number(id) }; },
  "checks.csv": (d) => table(CHECK_COLUMNS, allChecks(d).items),
  queue(d, q) {
    const kind = q.get("kind") ?? "unsure", checked = new Set(readChecks().map((c) => c.wafer_id));
    if (kind === "again") {
      const second = saved_(SECOND), first = readChecks().reverse().filter((c) => !c.saw_answer || second[c.wafer_id]).slice(0, AGAIN).map((c) => d.at.get(c.wafer_id));
      const again = first.length === AGAIN || Object.keys(second).length ? first.sort(mixed(d, 69621, 99989)).map((i) => d.id[i]) : [];
      return { ids: again, done: again.filter((i) => second[i]) };
    }
    const rows = kind === "sure" ? d.test.filter((i) => !unsure(d, i)).sort(mixed(d, 7919, 100003)).slice(0, SAMPLE)
      : kind === "no-label" ? Array.from(d.id.keys()).filter((i) => d.label[i] === NO_LABEL && unsure(d, i)).sort(ORDER.unsure(d)) : kind === "practice" ? CLASSES.flatMap((_, k) => d.test.filter((i) => d.label[i] === k).sort(mixed(d, 7919, 100003)).slice(0, PRACTICE)).sort(mixed(d, 48271, 99991))
      : kind === "lot" ? inLot(d, lotName(q.get("lot") ?? "")).filter((i) => unsure(d, i)) : d.test.filter((i) => unsure(d, i)).sort(ORDER.unsure(d));
    const ids = rows.map((i) => d.id[i]);
    return { ids, done: ids.filter((i) => checked.has(i)) };
  },
  async selftest(d, q) {
    const n = Number(q.get("wafers") ?? 20);
    let same = 0;
    const list = Array.from({ length: n }, () => pickOne(d.test));
    await run(EMPTY);
    const start = performance.now();
    for (const i of list) same += await isSame(d, run, i);
    return { wafers: n, same, milliseconds: (performance.now() - start) / n };
  },
};

function page(d, q) {
  const list = filtered(d, q), n = Number(q.get("page") ?? 1);
  return { total: list.length, page: n, pages: Math.max(1, Math.ceil(list.length / PAGE)), items: list.slice((n - 1) * PAGE, n * PAGE).map((i) => fields(d, i)) };
}
async function oneWafer(d, id) {
  const i = find(d, id), w = fields(d, i), out = await run({ rows: w.rows, cols: w.cols, cells: cellsOf(d, i) });
  return { ...w, first_look: d.first_look[d.answer[i]], probabilities: out.probabilities, heat: out.heat, same_lot: d.lots[d.lot[i]].wafers, my_check: allChecks(d).items.find((c) => c.wafer_id === w.wafer_id) ?? null };
}
function oneLot(d, name) {
  const l = d.lots.find((x) => x.lot === lotName(name)) ?? fail("This lot is not in the test."), t = lotTable(d);
  return { ...l, first_look: d.first_look[CLASSES.indexOf(l.top_type)], average: t.average, upper: upper(t.average, l.wafers), usual_places: t.usual_places,
    repeated_as: d.lots.filter((x) => x.repeat_of === l.lot).map((x) => x.lot).sort((a, b) => a.slice(3) - b.slice(3)), items: inLot(d, l.lot).map((i) => fields(d, i)) };
}

export async function api(address, { method = "GET", body } = {}) {
  const [path, query] = address.split("?"), [name, id] = path.split("/"), d = await ready();
  return ROUTES[name](d, new URLSearchParams(query), id, body, method);
}
