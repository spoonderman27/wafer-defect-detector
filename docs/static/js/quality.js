import { api } from "./source.js";
import { arrowKeys, CLASSES, count, drawAll, fold, html, icon, keepFolds, percent, put, tiles, type, typeName } from "./core.js";

const f = (v) => v.toFixed(3);
/** Share of the wafers with a defect label that get the same name from the model. */
const rightName = (m) => m.slice(1).reduce((s, row, i) => s + row[i + 1], 0) / m.slice(1).flat().reduce((s, n) => s + n, 0);

export default async function quality(room, query, { go, mind }) {
  const [q, wrong, model] = await Promise.all([api("quality"), api("wafers?result=wrong&sort=sure"), api("about")]);
  const { baseline: b, final: m } = q.scores, c = q.check, weak = [...CLASSES].sort((x, y) => m.per_class_f1[x] - m.per_class_f1[y]).slice(0, 2);
  put(room, html`
    <section class="card trust"><h2>Can I trust it?</h2>
      <p><strong>Yes, to sort wafers and to show where to look first. No, to decide alone about a lot.</strong></p>
      <ul class="notes">
        <li>It finds <strong>${percent((c.defects - c.missed) / c.defects)}</strong> of the defect wafers (${count(c.defects - c.missed)} of ${count(c.defects)}). ${percent(rightName(q.confusion))} also get the right name.</li>
        <li>It gives a false alarm on <strong>${percent(c.false_alarms / c.normal)}</strong> of the wafers without a pattern (<a href="#/wafers?label=none&amp;answer=any-defect">${count(c.false_alarms)}</a> of ${count(c.normal)}).</li>
        <li>If it is not sure, a person checks the wafer: <strong>${percent(c.test_share)}</strong> of all wafers. Of the others, <strong>${percent(c.test_accuracy_rest)}</strong> have the same answer as the label.</li>
        <li><strong>${count(c.missed_unseen)}</strong> defect wafers are called “no pattern” and <a href="#/wafers?label=any-defect&amp;answer=none&amp;check=no">nobody checks them</a>.</li>
        <li>It is weakest on <strong>${typeName(weak[0])}</strong> and <strong>${typeName(weak[1])}</strong>. Look at these answers with more care.</li>
        <li>It was tested only on one public dataset. On wafers of another factory it can be much worse.</li></ul></section>
    <dl class="card figures">
      <div><dt>Main score (macro F1)</dt><dd>${f(m.macro_f1)}</dd><dd>The average score of the 9 patterns. 1 is perfect. With other test wafers it would probably be between ${f(m.ci95[0])} and ${f(m.ci95[1])}.</dd></div>
      <div><dt>A simple model has</dt><dd>${f(b.macro_f1)}</dd><dd>We compare with it to see if the large model is worth it. (${b.name})</dd></div>
      <div><dt>Same answer as the label</dt><dd>${percent(m.accuracy)}</dd><dd>Always saying “no pattern” already gives ${percent(q.scores.dummy.accuracy)}, so do not trust this number alone.</dd></div>
      <div><dt>Speed</dt><dd>${q.speed.lowest} to ${q.speed.highest}</dd><dd>wafers in one second on the processor of a laptop. A warm laptop is slower.</dd></div>
    </dl>
    <p class="lead">These scores are from the test: ${count(c.defects + c.normal)} wafers that the model never saw before. The test was opened once, after all choices about the model were made. The two limits for the human check were changed later, with other wafers. So the numbers about the human check are a little less strict. This is version ${model.version}: the same model as version 1.0, with new limits for the human check. <a href="#/about">More about the version</a></p>
    ${fold("patterns", "Which patterns does it know well?", html`<p class="soft">F1 joins two questions: does it find the pattern, and is it right when it says so? 1 is perfect. Bar: this model. Black line: the simple model.</p>
      <ul class="rows scores">${CLASSES.map((x, i) => html`<li><a href="#/wafers?label=${x}&amp;result=wrong&amp;sort=sure"><span class="type">${icon(x)}</span><span class="name">${typeName(x)}</span><span class="track"><i style="width:${m.per_class_f1[x] * 100}%"></i><em style="left:${b.per_class_f1[x] * 100}%"></em></span><span class="number"><strong>${f(m.per_class_f1[x])}</strong><span class="wide soft small">simple model ${f(b.per_class_f1[x])}, ${count(q.confusion[i].reduce((s, v) => s + v, 0))} wafers</span></span></a></li>`)}</ul>
      <p class="small soft">Open a pattern to see its wafers where answer and label are different.</p>`, true)}
    ${fold("mix", "Which patterns does it mix up?", html`<div class="two mix"><div><h3>The most common differences</h3>
        <ul class="rows pairs">${pairs(q.confusion).map(([i, j, n]) => html`<li><a href="#/wafers?label=${CLASSES[i]}&amp;answer=${CLASSES[j]}&amp;sort=sure"><span class="type">${icon(CLASSES[i])}</span><span class="name">Label ${typeName(CLASSES[i])}, answer ${typeName(CLASSES[j])}</span><span class="number">${count(n)}</span></a></li>`)}</ul></div>
      <div><h3>All combinations</h3><p class="soft">Each row is a label, each column an answer. The numbers from top left to bottom right are the same as the label. Open a number to see its wafers.</p>
        <p class="swipe">Swipe the table sideways to see all columns.</p><div class="scroll">${matrix(q.confusion)}</div></div></div>`)}
    ${fold("person", "When does a person check a wafer?", html`<div class="two"><div>
        <p>“No pattern” needs at least ${percent(c.limits.none)} confidence, a named defect ${percent(c.limits.defect, 0)}. If it is lower, a person checks. A missed defect counts as much as ${c.missed_weight} other mistakes, because a bad chip costs more the later it is found. At most 5% of the wafers go to a person. The limits were chosen on other wafers (validation), but after the test was opened.</p>
        <table><tbody>
          <tr><td>Wafers for a person</td><td class="r"><strong>${percent(c.test_share)}</strong></td></tr>
          <tr><td>The other wafers: same answer as the label</td><td class="r"><strong>${percent(c.test_accuracy_rest)}</strong></td></tr>
          <tr><td>The other wafers with a defect label</td><td class="r"><strong>${percent(q.after_test.rest_same_as_label.defects)}</strong></td></tr>
          <tr><td>Share of all mistakes that a person sees</td><td class="r"><strong>${percent(c.test_errors_caught)}</strong></td></tr>
          <tr><td><a href="#/wafers?label=any-defect&amp;answer=none">Missed defects</a> (called “no pattern”)</td><td class="r"><strong>${count(c.missed)}</strong> of ${count(c.defects)}</td></tr>
          <tr><td><a href="#/wafers?label=any-defect&amp;answer=none&amp;check=no">Missed, and nobody checks them</a></td><td class="r"><strong>${count(c.missed_unseen)}</strong></td></tr></tbody></table>
        <p class="small soft">On wafers without a label, more wafers need a check: ${percent(c.extra_share)}. The reason is not known. Maybe the experts gave a label mostly to clear wafers.</p></div>
      <div><h3>What if a person checks more?</h3><p class="soft">Measured on ${count(c.curve_wafers)} other wafers (validation), ${count(c.curve_defects)} of them with a defect. The large point is the choice of this project.</p><div id="curve"></div></div></div>`)}
    ${fold("honest", "Is the confidence honest?", html`<div class="two"><div>
        <p>If the model says 80%, it should be right in 80% of the wafers. Points on the dashed line are honest. Points below it mean that the model is too sure.</p>
        <p>The average distance is ${percent(q.calibration.after)}, because most wafers are easy. When it names a defect, it is ${percent(q.after_test.defect_answers.confidence, 0)} confident on average, but right in ${percent(q.after_test.defect_answers.right, 0)}.</p>
        <p class="small soft">The number at each point says how many wafers it stands for.</p></div><div id="reliability"></div></div>`)}
    ${fold("cheat", "Does it look at the pattern, or does it cheat?", html`<p>A model could use only the size of the wafer and the number of failed dies. These tests change the wafers to find out. They use the validation wafers, not the test wafers.</p>
      <p class="swipe">Swipe the table sideways to see all columns.</p><div class="scroll"><table><thead><tr><th>Test</th><th class="r">Macro F1</th><th>What it says</th></tr></thead>
      <tbody>${q.stress.map((s) => html`<tr><td>${s.name}</td><td class="r"><strong>${f(s.macro_f1)}</strong></td><td>${s.meaning}</td></tr>`)}</tbody></table></div>`)}
    ${fold("sure", "Mistakes where the model was very sure", html`<p>These are the most useful ones. Look at them and decide yourself: in some of them the label looks wrong, not the model.</p>
      <div id="wrong">${tiles(wrong.items.slice(0, 12))}</div>
      <p class="buttons after"><a class="button" href="#/wafers?result=wrong&amp;sort=sure">See all ${count(wrong.total)} differences</a></p>`)}
    ${fold("limits", "What can it not do?", html`<ul class="notes">${q.limits.map((x) => html`<li>${x}</li>`)}</ul>`)}`);
  const table = room.querySelector(".matrix");
  table.addEventListener("click", (e) => {
    const cell = e.target.closest("[data-cell]");
    if (cell) { const [label, answer] = cell.dataset.cell.split("|"); go("wafers", { label, answer, sort: "sure" }); }
  });
  arrowKeys(table, "[data-cell]", CLASSES.length);
  return () => {
    keepFolds(room, mind);
    const box = room.querySelector("#reliability"), curve = room.querySelector("#curve");
    const draw = () => {
      if (box.clientWidth) { put(box, reliability(q.calibration.bins, box.clientWidth)); arrowKeys(box, "g[data-tip]"); }
      if (curve.clientWidth) { put(curve, work(c.curve, curve.clientWidth)); arrowKeys(curve, "g[data-tip]"); }
      drawAll(room.querySelector("#wrong"), wrong.items);
    };
    draw();
    return draw;
  };
}

/** The largest numbers outside the diagonal: [label, answer, wafers]. */
const pairs = (rows) => rows.flatMap((row, i) => row.map((n, j) => [i, j, n])).filter(([i, j]) => i !== j).sort((a, b) => b[2] - a[2]).slice(0, 8);

function matrix(rows) {
  return html`<table class="matrix"><thead><tr><th scope="col" class="corner">Answer →<br>Label ↓</th>${CLASSES.map((c) => html`<th scope="col"><span>${typeName(c)}</span></th>`)}</tr></thead>
    <tbody>${rows.map((row, i) => {
      const sum = row.reduce((s, v) => s + v, 0) || 1;
      return html`<tr><th scope="row">${typeName(CLASSES[i])}</th>${row.map((v, j) => {
        const s = v / sum, t = Math.pow(s, 0.6), mix = (a, b) => Math.round(a + (b - a) * t);
        return html`<td><button ${v ? "" : html`disabled`} data-cell="${CLASSES[i]}|${CLASSES[j]}" data-tip="Label ${typeName(CLASSES[i])}, answer ${typeName(CLASSES[j])}: ${count(v)} wafers\n${percent(s)} of this label" aria-label="Label ${typeName(CLASSES[i])}, answer ${typeName(CLASSES[j])}: ${v}"
          style="${v ? html`background:rgb(${mix(238, 23)} ${mix(243, 86)} ${mix(246, 124)});color:${t > 0.7 ? "#fff" : "#17242b"}` : ""}">${v ? count(v) : "0"}</button></td>`;
      })}</tr>`;
    })}</tbody></table>`;
}

const TICKS = [0, 0.25, 0.5, 0.75, 1];

/** How often the model is right at each confidence. */
function reliability(bins, width) {
  const W = Math.max(280, Math.min(width, 520)), H = Math.min(W, 360), left = 48, right = 32, top = 32, bottom = 44;
  const x = (v) => left + (W - left - right) * v, y = (v) => top + (H - top - bottom) * (1 - v);
  // The number stands under the point where no line crosses it. The last one stands above.
  const label = (b, next) => (next
    ? html`<text x="${x(b.confidence) + (next.accuracy > b.accuracy ? 6 : 0)}" y="${y(b.accuracy) + (next.accuracy > b.accuracy ? 20 : 26)}" text-anchor="${next.accuracy > b.accuracy ? "start" : "middle"}">${count(b.wafers)}</text>`
    : html`<text x="${x(b.confidence)}" y="${y(b.accuracy) - 10}" text-anchor="middle">${count(b.wafers)}</text>`);
  return html`<svg class="chart" style="max-width:${W}px" viewBox="0 0 ${W} ${H}" role="group" aria-label="Chart: confidence of the model and how often it is right">
    ${TICKS.map((v) => html`<line x1="${left}" x2="${W - right}" y1="${y(v)}" y2="${y(v)}" stroke="#d5dde1"/><text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${v * 100}%</text><text x="${x(v)}" y="${H - bottom + 18}" text-anchor="middle">${v * 100}%</text>`)}
    <line x1="${x(0)}" y1="${y(0)}" x2="${x(1)}" y2="${y(1)}" stroke="#52636c" stroke-width="1.5" stroke-dasharray="6 4"/>
    <polyline points="${bins.map((b) => `${x(b.confidence)},${y(b.accuracy)}`).join(" ")}" fill="none" stroke="#1f6f9f" stroke-width="2"/>
    ${bins.map((b, i) => html`<g role="img" aria-label="Confidence about ${percent(b.confidence, 0)}: right ${percent(b.accuracy, 0)} of the time, ${count(b.wafers)} wafers" data-tip="Confidence about ${percent(b.confidence, 0)}\nRight ${percent(b.accuracy, 0)} of the time\n${count(b.wafers)} wafers"><circle cx="${x(b.confidence)}" cy="${y(b.accuracy)}" r="12" fill="transparent"/><circle cx="${x(b.confidence)}" cy="${y(b.accuracy)}" r="5" fill="#1f6f9f" stroke="#fff" stroke-width="2"/>${label(b, bins[i + 1])}</g>`)}
    <text transform="translate(${x(0.2)} ${y(0.2) - 14}) rotate(${-Math.atan2(y(0) - y(1), x(1) - x(0)) * 180 / Math.PI})">Honest</text>
    <text x="${x(0.5)}" y="${H - 6}" text-anchor="middle">Confidence of the model</text>
    <text class="strong" x="${left}" y="14">How often it is right</text></svg>`;
}

/** More work for a person, fewer missed defects. */
function work(points, width) {
  const W = Math.max(280, Math.min(width, 520)), H = 280, left = 40, right = 24, top = 32, bottom = 44;
  const high = Math.ceil(Math.max(...points.map((p) => p.missed)) / 50) * 50, far = Math.ceil(Math.max(...points.map((p) => p.share)) * 20) / 20;
  const x = (v) => left + (W - left - right) * v / far, y = (v) => top + (H - top - bottom) * (1 - v / high);
  return html`<svg class="chart" style="max-width:${W}px" viewBox="0 0 ${W} ${H}" role="group" aria-label="Chart: share of wafers that a person checks, and missed defects that nobody sees">
    ${[0, 0.25, 0.5, 0.75, 1].map((v) => html`<line x1="${left}" x2="${W - right}" y1="${y(v * high)}" y2="${y(v * high)}" stroke="#d5dde1"/><text x="${left - 8}" y="${y(v * high) + 4}" text-anchor="end">${Math.round(v * high)}</text>`)}
    ${Array.from({ length: Math.round(far / 0.05) + 1 }, (_, i) => html`<text x="${x(i * 0.05)}" y="${H - bottom + 18}" text-anchor="middle">${i * 5}%</text>`)}
    <polyline points="${points.map((p) => `${x(p.share)},${y(p.missed)}`).join(" ")}" fill="none" stroke="#1f6f9f" stroke-width="2"/>
    ${points.map((p) => html`<g role="img" aria-label="${percent(p.share)} of the wafers checked: ${p.missed} missed defects that nobody sees, ${p.false_alarms} false alarms" data-tip="A person checks ${percent(p.share)} of the wafers\n${p.missed} missed defects that nobody sees\n${p.false_alarms} false alarms that nobody sees\nLimits: ${percent(p.none)} and ${percent(p.defect, 0)}">
      <circle cx="${x(p.share)}" cy="${y(p.missed)}" r="12" fill="transparent"/><circle cx="${x(p.share)}" cy="${y(p.missed)}" r="${p.chosen ? 8 : 4}" fill="${p.chosen ? "#17242b" : "#1f6f9f"}" stroke="#fff" stroke-width="2"/>${p.chosen ? html`<text class="strong" x="${x(p.share) + 12}" y="${y(p.missed) - 10}">${p.missed} at ${percent(p.share)}</text>` : ""}</g>`)}
    <text x="${left + (W - left - right) / 2}" y="${H - 6}" text-anchor="middle">Wafers that a person checks</text>
    <text class="strong" x="0" y="14">Missed defects that nobody sees</text></svg>`;
}
