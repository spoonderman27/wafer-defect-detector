// A person looks at a wafer first, without seeing the answer of the model. Every decision is saved.
import { api } from "./source.js";
import { CLASSES, count, day, drawMap, html, icon, percent, put, saveFile, some, sure, toast, typeName, unpack } from "./core.js";

const LISTS = {
  unsure: ["Unsure, with a label", "The model was not sure about these wafers. The most unsure one comes first."],
  "no-label": ["Unsure, without a label", "Nobody can say if the model is right here, so your eyes help most. The most unsure one comes first."],
  sure: ["Sample of sure answers", "50 random wafers that nobody would check. This shows how often the model is wrong when it is sure."],
  practice: ["Practice", "10 real wafers of each pattern, mixed. Good for learning the patterns."],
  again: ["The same wafers again", "The first 20 wafers that you checked, in another order. This shows if you decide the same way twice."],
};
const AGAIN = 20;
const sign = (c) => (CLASSES.includes(c) ? icon(c) : html`<b class="sign" aria-hidden="true">${c === "not sure" ? "?" : "2"}</b>`);
const CHOICES = [...CLASSES, "two patterns", "not sure"];

export default async function check(room, query, { go, current }) {
  const single = query.get("wafer"), lot = query.get("lot"), kind = single ? "one" : lot ? "lot" : Object.hasOwn(LISTS, query.get("list")) ? query.get("list") : "unsure";
  const [about, q, mine] = await Promise.all([api("about"), single ? { ids: [Number(single)], done: [] } : api(`queue?${new URLSearchParams({ kind, lot: lot ?? "" })}`), api("checks")]);
  const done = new Set(q.done), text = LISTS[kind]?.[1] ?? (lot ? `The unsure wafers of ${lot}.` : "One wafer that you chose.");
  let stats = mine, wafer = null, decision = null, hint = false, last = null, noteOnTheWay = null, busy = false;       // busy: the person already works here, so the focus may move
  let changed = 0;             // when the buttons changed the last time
  put(room, html`
    <form class="filters pick-list"><label>Which wafers?<select name="list">${LISTS[kind] ? "" : html`<option value="" selected>${lot ? `Unsure wafers of ${lot}` : `Wafer ${single}`}</option>`}${Object.entries(LISTS).map(([k, [name]]) => html`<option value="${k}" ${k === kind ? html`selected` : ""}>${name}</option>`)}</select></label></form>
    <p class="lead">${text}<span class="wide"> Look at the map and choose what you see. Then you see the answer of the model and the label.</span></p>
    <section class="card check-card"><div class="progress"><span id="where" role="status"></span><span class="track" aria-hidden="true"><i></i></span></div>
      <div class="check-grid"><canvas class="map" id="board" role="img" aria-label="Wafer map to check"></canvas><div id="ask"></div></div></section>
    <section class="card" id="mine"></section>`);
  const ask = room.querySelector("#ask"), where = room.querySelector("#where"), bar = room.querySelector(".progress i"), board = room.querySelector("#board");
  const next = () => q.ids.find((id) => !done.has(id));

  const paint = () => { if (wafer) drawMap(board, { ...wafer, cells: unpack(wafer.cells) }); };
  const progress = () => {
    const n = q.ids.length;
    where.textContent = kind === "one" ? `Wafer ${single}` : `${count(done.size)} of ${count(n)} checked`;
    bar.style.width = `${n ? done.size / n * 100 : 0}%`;
  };
  const question = () => { changed = performance.now(); put(ask, html`<h2 tabindex="-1">What do you see?</h2>
    <div class="choices">${CHOICES.map((c, i) => html`<button data-choice="${c}">${sign(c)}<span>${typeName(c)}</span>${i < 9 ? html`<kbd class="wide">${i + 1}</kbd>` : ""}</button>`)}</div>
    <p class="hint-line">${kind === "again" ? "" : hint ? html`The model says <strong>${typeName(wafer.answer)}</strong>, ${sure(wafer.confidence, 0)} confident.` : html`<button class="plain" id="hint">Show the answer of the model first</button>`}</p>
    <p class="small soft">${count(wafer.failed_dies)} of ${count(wafer.dies)} dies failed (${percent(wafer.fail_rate, 0)}).</p>`); if (busy) ask.querySelector("h2").focus({ preventScroll: true }); };
  const answer = () => {
    changed = performance.now();
    const same = (name) => (decision === name ? "✓ same" : "✕ different"), left = next(), first = kind === "again" ? stats.items.find((c) => c.wafer_id === wafer.wafer_id)?.decision : null;
    put(ask, html`<h2 tabindex="-1">You: ${typeName(decision)}</h2>
      <ul class="compare">${first ? html`<li>${sign(first)}<span>Your first check: <strong>${typeName(first)}</strong></span><span>${same(first)}</span></li>` : ""}<li>${icon(wafer.answer)}<span>Model: <strong>${typeName(wafer.answer)}</strong>, ${sure(wafer.confidence, 0)} confident</span><span>${same(wafer.answer)}</span></li>
        ${wafer.label ? html`<li>${icon(wafer.label)}<span>Label: <strong>${typeName(wafer.label)}</strong></span><span>${same(wafer.label)}</span></li>` : html`<li><b class="sign" aria-hidden="true">–</b><span>This wafer has no label.</span></li>`}</ul>
      <div class="buttons after">${left != null ? html`<button class="main big" id="next">Next wafer</button>` : html`<a class="button main big" href="${lot ? `#/lot?name=${lot}` : single ? `#/lot?name=${wafer.lot}` : "#/check?list=practice"}">${single || lot ? "Open the lot" : "Practice"}</a>`}
        ${first ? "" : html`<button id="undo">Undo</button>`}<button data-open="${wafer.wafer_id}">Details</button></div>
      <p class="small soft">The label is what an expert wrote. Experts can also be wrong.</p>
      ${first ? "" : html`<label class="note-field">Note (you can leave it empty)<input id="note" maxlength="500" autocomplete="off" enterkeyhint="done" value="${wafer.my_check?.note ?? ""}"></label>`}`);
    (ask.querySelector("#next") ?? ask.querySelector("h2")).focus({ preventScroll: true });
  };
  /** You, the model and the label, only for the wafers of this list. */
  const listResult = () => {
    if (kind === "again") return "The result is below.";
    const ids = new Set(q.ids), here = stats.items.filter((c) => ids.has(c.wafer_id) && CLASSES.includes(c.decision)), other = here.filter((c) => c.decision !== c.model_answer).length;
    return `In this list you named the pattern of ${some(here.length, "wafer")}. For ${other} of them, you and the model do not agree.`;
  };
  const load = async (id) => {
    if (id == null) {
      wafer = null;
      try { stats = await api("checks"); } catch { /* the last known numbers stay */ }
      if (!current()) return;
      progress();
      const few = kind === "again" && !q.ids.length;
      put(ask, html`<h2>${few ? "First check some wafers" : q.ids.length ? "All wafers of this list are checked" : "No wafer needs a check here"}</h2><p>${few ? html`You need ${AGAIN} checks that you made before you saw the answer. You have ${count(mine.blind)}. <a href="#/check?list=practice">Go to Practice</a>` : q.ids.length ? listResult() : "The model is sure about all wafers of this lot."}</p>`);
      board.hidden = true;
      return;
    }
    put(ask, html`<p class="loading">Loading the wafer</p>`);
    try {
      const w = await api(`wafers/${id}`);
      if (!current()) return;
      wafer = w; decision = null; hint = false;
      progress(); paint(); question();
    } catch (e) {
      put(ask, html`<p role="alert">${e.message}</p><button id="again">Try again</button>`);
      ask.querySelector("#again").addEventListener("click", () => load(id));
    }
  };
  // The window of a wafer and the page of a lot show the answers. So checks that start there are never "blind".
  const save = async (note = wafer.my_check?.note ?? "") => api("checks", { method: "POST", body: { wafer_id: wafer.wafer_id, decision, note, saw_answer: hint || kind === "one" || kind === "lot", second: kind === "again" } });
  const choose = async (c) => {
    if (!wafer || decision) return;
    decision = c;
    ask.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    try {
      await save();
      done.add(wafer.wafer_id);
      last = wafer.wafer_id;
      progress(); answer(); summary();
    } catch (e) { decision = null; question(); toast(e.message); }
  };
  const summary = async () => {
    try { stats = await api("checks"); } catch { return; }
    if (current()) table();
  };
  const table = () => {
    const s = stats, shown = s.items.slice(0, 8);
    put(room.querySelector("#mine"), html`<h2>Your checks: ${count(s.items.length)}</h2>
      ${s.items.length ? html`<p>${s.named ? html`You named the pattern of ${some(s.named, "wafer")} before you opened the answer. ${s.with_label ? html`Same as the label: <strong>${count(s.same_as_label)} of ${count(s.with_label)}</strong>. ` : ""}Same as the model: <strong>${count(s.same_as_model)} of ${count(s.named)}</strong>.` : "Checks that you made after you opened the answer are not compared with the model."}</p>
        ${s.twice ? html`<p>You checked ${some(s.twice, "wafer")} two times. Same decision both times: <strong>${count(s.same_twice)} of ${count(s.twice)}</strong>.</p>` : ""}
        <ul class="my-list">${shown.map((c) => html`<li><button data-open="${c.wafer_id}">${sign(c.decision)}<span><strong>${typeName(c.decision)}</strong><span class="small">Wafer ${c.wafer_id}, ${day(c.checked_at)}${c.note ? `, “${c.note}”` : ""}</span></span><span class="small">${c.label ? (c.label === c.decision ? "✓ same as label" : `✕ label: ${typeName(c.label)}`) : "no label"}</span></button></li>`)}</ul>
        ${s.items.length > 8 ? html`<p class="small soft">The file has all ${count(s.items.length)} checks.</p>` : ""}
        <div class="buttons after"><button id="csv">Save all checks (CSV)</button></div>`
      : html`<p class="soft">Nothing yet.</p>`}
      <p class="small soft">Your checks are saved ${about.phone_app ? "only on this device" : "on the computer that runs the dashboard"}. They never change the model or its scores.</p>`);
  };
  room.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b || (ask.contains(b) && e.detail > 0 && performance.now() - changed < 500)) return;        // the second half of a double click
    busy = true;
    if (b.dataset.choice) choose(b.dataset.choice);
    else if (b.id === "hint") { hint = true; question(); }
    else if (b.id === "next") { board.scrollIntoView({ block: "nearest" }); load(next()); }
    else if (b.id === "undo") {
      await noteOnTheWay?.catch(() => {});
      const before = wafer.my_check;           // after "Change", Undo brings the first decision back
      try {
        await (before ? api("checks", { method: "POST", body: { wafer_id: last, decision: before.decision, note: before.note, saw_answer: true } }) : api(`checks/${last}`, { method: "DELETE" }));
      } catch (err) { toast(err.message); return; }
      if (before) toast(`Your first decision is back: ${typeName(before.decision)}.`);
      done.delete(last);
      decision = null; hint = true; progress(); question(); summary();
    } else if (b.id === "csv") {
      try { await saveFile("my_checks.csv", await api("checks.csv")); } catch (err) { toast(err.message); }
    }
  });
  room.addEventListener("change", async (e) => {
    if (e.target.name === "list" && e.target.value) { go("check", { list: e.target.value }); return; }
    if (e.target.id !== "note") return;
    try { await (noteOnTheWay = save(e.target.value)); toast("The note is saved."); summary(); } catch (err) { toast(err.message); }
  });
  const keys = (e) => {
    if (!room.isConnected) { removeEventListener("keydown", keys); return; }
    if (e.ctrlKey || e.altKey || e.metaKey || e.target.closest?.("input, select, textarea, dialog")) return;
    if (/^[1-9]$/.test(e.key) && !e.repeat) choose(CLASSES[e.key - 1]);
  };
  const deleted = (e) => {
    if (!room.isConnected) { removeEventListener("check-deleted", deleted); return; }
    done.delete(e.detail);
    if (last === e.detail) ask.querySelector("#undo")?.remove();
    progress(); summary();
  };
  return () => {
    addEventListener("keydown", keys);
    addEventListener("check-deleted", deleted);
    table();
    load(kind === "one" ? Number(single) : next());
    return paint;
  };
}
