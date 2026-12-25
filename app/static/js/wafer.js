// The window with one wafer: answer, big map, confidence for each pattern, heatmap, and the check of a person.
import { api } from "./source.js";
import { bars, count, day, drawMap, html, icon, percent, put, state, sure, toast, type, typeName, unpack } from "./core.js";

const dialog = document.getElementById("wafer-dialog");
let list = [], open = null;       // the wafers of the page behind the window, for Previous and Next

dialog.addEventListener("click", async (e) => {
  if (e.target === dialog || e.target.closest("[data-close]")) { dialog.close(); return; }
  const link = e.target.closest("a"), other = e.target.closest("[data-show]"), forget = e.target.closest("[data-forget]");
  if (link) {
    e.preventDefault();
    if (link.hash !== location.hash) { history.replaceState(null, ""); location.replace(link.href); }       // Safari would keep the old state
    dialog.close();
  }
  if (other) fill(other.dataset.show);
  if (forget) {
    try { await api(`checks/${open}`, { method: "DELETE" }); toast("Your check is deleted."); dispatchEvent(new CustomEvent("check-deleted", { detail: Number(open) })); fill(open); } catch (err) { toast(err.message); }
  }
});
dialog.addEventListener("keydown", (e) => {
  const step = { ArrowLeft: "back", ArrowRight: "on" }[e.key];
  if (step && !e.target.closest("input, select, textarea")) dialog.querySelector(`[data-go="${step}"]:enabled`)?.click();
});

// The open window is one step in the history of the browser, so Back closes the window and not the page.
const inHistory = () => Boolean(history.state?.wafer);
if (inHistory()) history.replaceState({ step: history.state.step }, "");
dialog.addEventListener("close", () => { if (inHistory()) history.back(); });
addEventListener("popstate", () => { if (inHistory()) openWafer(history.state.wafer, list); else if (dialog.open) dialog.close(); });
export const closeWafer = () => { if (dialog.open) dialog.close(); };

export function openWafer(id, all = []) {
  list = all.map(String);
  if (!inHistory()) history.pushState({ ...history.state, wafer: id }, "");
  if (!dialog.open) { put(dialog, ""); dialog.showModal(); }
  return fill(id);
}

async function fill(id) {
  open = String(id);
  const at = list.indexOf(open), focus = dialog.contains(document.activeElement) ? document.activeElement.dataset.go : null;
  if (inHistory()) history.replaceState({ ...history.state, wafer: open }, "");
  put(dialog, html`<div class="dialog-head"><h2 id="wafer-title">Wafer ${open}</h2>
      ${list.length > 1 ? html`<div class="turn"><button data-go="back" data-show="${list[at - 1]}" ${at > 0 ? "" : html`disabled`} aria-label="Previous wafer">‹</button><button data-go="on" data-show="${list[at + 1]}" ${at < list.length - 1 ? "" : html`disabled`} aria-label="Next wafer">›</button></div>` : ""}
      <button data-close>Close</button></div>
    <div class="dialog-body"><p class="loading">Loading the wafer</p></div>`);
  dialog.querySelector(focus ? `[data-go="${focus}"]:enabled` : "[data-close]")?.focus();
  const body = dialog.querySelector(".dialog-body");
  let w;
  try {
    w = await api(`wafers/${open}`);
  } catch (e) {
    put(body, html`<div><h3>This wafer could not be opened</h3><p>${e.message}</p><button class="main" data-show="${open}">Try again</button></div>`);
    return;
  }
  api(`seen/${open}`, { method: "POST" }).catch(() => {});      // a later check of this wafer is not blind any more
  if (!body.isConnected) return;     // another wafer was opened meanwhile
  put(body, html`
    <div class="wafer-left">
      <p class="answer">${icon(w.answer)}<span>${typeName(w.answer)}<small>${sure(w.confidence)} confident</small></span></p>
      <p class="states">${state(w)}</p>
      <canvas class="map" role="img" aria-label="Wafer map with ${w.failed_dies} failed dies of ${w.dies}"></canvas>
      <div class="switch"><button data-view="map" aria-pressed="true">Failed dies</button><button data-view="heat" aria-pressed="false">Where the model looked</button></div>
      <p class="small soft" id="view-note"></p>
    </div>
    <div>
      <dl class="facts">
        <dt>Label</dt><dd>${w.label ? type(w.label) : "No label is used for this wafer."}</dd>
        <dt>Your check</dt><dd>${w.my_check ? html`<strong>${typeName(w.my_check.decision)}</strong>, ${day(w.my_check.checked_at)}${w.my_check.second_decision ? `, second time: ${typeName(w.my_check.second_decision)}` : ""}${w.my_check.note ? html`<br>“${w.my_check.note}”` : ""}<br><a href="#/check?wafer=${w.wafer_id}">Change</a> <button class="plain" data-forget>Delete</button>` : html`<a href="#/check?wafer=${w.wafer_id}">Check this wafer yourself</a>`}</dd>
        <dt>Lot</dt><dd><a href="#/lot?name=${w.lot}">${w.lot}</a>, place ${w.place} of 25, ${count(w.same_lot)} ${w.same_lot === 1 ? "wafer" : "wafers"} here</dd>
        <dt>Dies</dt><dd class="number">${count(w.failed_dies)} of ${count(w.dies)} failed (${percent(w.fail_rate)})</dd>
        ${w.answer === "none" ? "" : html`<dt>First look</dt><dd>${w.first_look} <span class="small soft">(an idea where to start, not proof)</span></dd>`}
      </dl>
      <h3>Confidence for each pattern</h3>
      ${bars(w.probabilities)}
    </div>`);
  const map = { cells: unpack(w.cells), rows: w.rows, cols: w.cols };
  const canvas = body.querySelector("canvas"), note = body.querySelector("#view-note");
  const show = (view) => {
    drawMap(canvas, map, view === "heat" ? w.heat : null);
    note.textContent = view === "heat"
      ? "Dark blue areas gave the most evidence for this answer. Black dots are failed dies. This is a rough hint, not the cause of the defect."
        + (w.answer === "none" ? " For “no pattern” it says little, because there is no shape to find." : "")
      : "Orange dies failed the test, grey dies are good.";
    body.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.view === view));
  };
  body.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
  show("map");
}
