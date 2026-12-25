// The word list. Every technical word of the app in one or two short sentences.
import { html, icon, put, typeName } from "./core.js";

const PATTERNS = {
  none: "The failed dies are spread without a clear shape.", Center: "A group of failed dies in the middle.", Donut: "A ring of failed dies between the middle and the edge.",
  "Edge-Loc": "Loc means local, in one place. A group of failed dies at one part of the edge.", "Edge-Ring": "A band of failed dies around the whole edge.",
  Loc: "Loc means local, in one place. A group of failed dies that is not in the middle and not at the edge.", "Near-full": "Almost every die failed.",
  Random: "Very many failed dies everywhere, without a clear shape.", Scratch: "A thin line or arc of failed dies.",
};
const WORDS = {
  "Wafer": "A thin round disc, mostly of silicon. Many chips are made on it at the same time.",
  "Die": "One chip on the wafer, before the wafer is cut. Every small square on a map is one die.",
  "Wafer map": "A picture of the wafer after the electrical test. Grey dies are good, orange dies failed.",
  "Defect pattern": "A shape of the failed dies. The shape can say where to look for the cause.",
  "Lot": "A group of up to 25 wafers that are made together. Every wafer has a place in its lot, from 1 to 25.",
  "Stacked map": "All wafers of a lot on top of each other. Dark places fail on many of the wafers.",
  "Yield": "The share of good dies.",
  "Model": "The computer program that names the pattern. It learned from 121,591 wafers with a label.",
  "Label": "The name that an expert gave to the wafer in the dataset. It is the best answer we have, but it can be wrong.",
  "Answer": "The name that the model gives to the wafer.",
  "Confidence": "How sure the model is about its answer, up to 99.9%.",
  "Needs a check": "The model is not sure enough, so a person should look at the wafer.",
  "Missed defect": "The label is a defect, but the model says “no pattern”.",
  "False alarm": "The label is “no pattern”, but the model says it is a defect.",
  "Test": "Wafers that the model never saw while it learned. They show how good it really is.",
  "Validation": "Other wafers that were used to choose the settings, before the test.",
  "Macro F1": "The main score. F1 joins two questions: does the model find a pattern, and is it right when it says so? Macro F1 is the average for all 9 patterns, so a rare pattern counts as much as a common one. 1 is perfect.",
  "Accuracy": "The share of wafers where answer and label are the same. It looks good too easily, because most wafers have no pattern.",
  "Baseline": "A simple method to compare with. A new model must be better than this.",
  "Pareto chart": "Bars sorted by size, the largest first. It shows which few problems make up most of the total.",
  "p-chart": "A quality chart. Each point is the share of bad wafers in one lot. The line above is the limit.",
  "Limit": "How high the share can go by luck alone. Above the limit, the lot is unusual.",
  "Heatmap": "Colours that show where the model found its evidence. It is a rough hint, not the cause.",
};
const dialog = document.getElementById("words-dialog");
// Like the window with one wafer, the word list is one step in the history, so Back closes it and not the page.
const inHistory = () => Boolean(history.state?.words);
if (inHistory()) history.replaceState({ step: history.state.step }, "");
dialog.addEventListener("click", (e) => {
  const link = e.target.closest("a");
  if (link) { e.preventDefault(); if (link.hash !== location.hash) { history.replaceState(null, ""); location.replace(link.href); } }
  if (link || e.target === dialog || e.target.closest("[data-close]")) dialog.close();
});
dialog.addEventListener("close", () => { if (inHistory()) history.back(); });
addEventListener("popstate", () => { if (inHistory()) openWords(); else if (dialog.open) dialog.close(); });

export function openWords(word) {
  put(dialog, html`<div class="dialog-head"><h2 id="words-title">Words</h2><button data-close>Close</button></div>
    <div class="words"><h3>The 9 patterns</h3>
      <dl class="patterns">${Object.entries(PATTERNS).map(([c, text]) => html`<div data-name="${c}">${icon(c)}<dt>${typeName(c)}</dt><dd>${text}</dd></div>`)}</dl>
      <h3>Other words</h3>
      <dl>${Object.entries(WORDS).map(([w, text]) => html`<div data-name="${w}"><dt>${w}</dt><dd>${text}</dd></div>`)}</dl>
      <p class="phone"><a href="#/about">About this app, and use it on an iPhone</a></p></div>`);
  if (!inHistory()) history.pushState({ ...history.state, words: true }, "");
  if (!dialog.open) dialog.showModal();
  const row = word && dialog.querySelector(`[data-name="${CSS.escape(word)}"]`);
  if (row) { row.classList.add("found-word"); row.scrollIntoView({ block: "center" }); }
}
