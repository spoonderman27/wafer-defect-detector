import { api } from "./source.js";
import { arrowKeys, chartMarks, count, drawAll, drawMap, fold, html, icon, isPhone, keepFolds, lotRows, percent, put, some, type, typeName, unpack } from "./core.js";

export default async function overview(room, query, { go, mind }) {
  const [d, lots, queue] = await Promise.all([api("summary"), api("lots"), api("queue")]);
  const t = d.total, defects = d.types.filter((x) => x.name !== "none"), first = defects[0];
  const all = t.with_defect, share = percent(first.wafers / all, 0);
  const unusual = worstFirst(lots.lots.filter((l) => l.unusual)), full = lots.lots.filter((l) => l.defects === l.wafers).length;
  const done = queue.done.length, todo = queue.ids.length - done;
  put(room, html`
    <p class="lead wide">What the model found on ${count(t.wafers)} test wafers from ${count(t.lots)} lots. A wafer map shows which chips (dies) on a wafer passed or failed their test.</p>
    <a class="card first-answer phone" href="#/wafers?answer=${first.name}&amp;sort=sure"><canvas class="map" id="first"></canvas>
      <span><strong>Most common defect: ${typeName(first.name)}</strong><span>${share} of the wafers with a defect (${count(first.wafers)} of ${count(all)})</span></span></a>
    <section class="card todo"><h2>${count(queue.ids.length)} wafers need a person</h2>
      <p>The model is not sure about them. ${done ? `You have checked ${count(done)}.` : `That is ${percent(t.needs_check / t.wafers)} of the wafers with a label.`} In the same lots, <a href="#/check?list=no-label">${count(t.no_label_check)} wafers without a label</a> also need a person.</p>
      <a class="button main" href="#/check?list=unsure">${todo === 0 ? "See your checks" : done ? `Go on checking (${count(todo)} left)` : "Check unsure wafers"}</a></section>
    <section class="card pareto"><h2>${typeName(first.name)} is the most common defect: ${share} of the wafers with a defect</h2>
      <p class="wide">Pareto chart: the largest group first. The line adds the groups up to 100%. Click a bar to see the wafers.</p>
      <div class="key wide"><span><i style="background:#c9400b"></i>Share of all wafers with a defect</span><span><i style="background:#17242b;height:2px"></i>Added up from the left</span></div>
      <div id="pareto"></div><p class="chart-line" id="line"></p>
      <details><summary>Show as a table</summary><div class="scroll"><table><thead><tr><th>Pattern</th><th class="r">Wafers</th><th class="r">Share</th><th class="r">Added up</th><th class="r">Need a check</th><th class="r">Failed dies per wafer</th><th class="r">Share of failed dies</th></tr></thead>
        <tbody>${table(defects)}</tbody></table></div><p class="small soft">The last column counts dies and not wafers: how much of all failed dies on these wafers comes from this pattern.</p></details></section>
    <section class="card first-lots"><h2>Look at these lots first</h2>
      <p>${count(unusual.length)} of ${count(lots.lots.length)} lots are above their limit (the black line). In ${count(full)} of them, every wafer has a defect pattern.</p>
      ${lotRows(unusual.slice(0, 5))}
      <a class="button" href="#/lots">All lots</a></section>
    <dl class="card figures">
      <div><dt>Wafers in the test</dt><dd>${count(t.wafers)}</dd><dd>${percent(t.die_yield)} of their dies are good (die yield)</dd></div>
      <div><dt>With a defect pattern</dt><dd>${percent(all / t.wafers)}</dd><dd>${count(all)} wafers, <a href="#/wafers?answer=any-defect">see them</a>. Only wafers with a label count here, so this is not the defect rate of a factory.</dd></div>
      <div><dt>Defect wafers found</dt><dd>${percent(t.found / t.label_defect)}</dd><dd>${count(t.found)} of ${count(t.label_defect)} wafers with a defect label. ${percent(t.right_name / t.label_defect)} also get the right name. ${count(t.missed_unseen)} are called “no pattern” and <a href="#/wafers?label=any-defect&amp;answer=none&amp;check=no">nobody checks them</a>.</dd></div>
      <div><dt>Right without a check</dt><dd>${percent(t.automatic_right / t.automatic)}</dd><dd>of the ${count(t.automatic)} wafers that no person checks have the same answer as the label</dd></div>
    </dl>
    ${fold("types", "What do the 9 patterns look like?", html`
      <p class="soft">8 are defects, one is “no pattern”. These are real test wafers where the model was right. “Often linked to” is a starting point for a question, not proof of a cause.</p>
      <ul class="types">${d.defect_types.map((x, i) => html`<li><button data-open="${x.wafer_id}" aria-label="Open an example of ${typeName(x.name)}"><canvas class="map" data-i="${i}"></canvas></button>
        <div><h3>${typeName(x.name)}</h3><p>${x.looks_like}</p><p class="soft">${x.often_linked_to}</p></div></li>`)}</ul>`)}
    <nav class="card more-links phone" aria-label="More pages"><a href="#/ideas">AI ideas for quality work<span aria-hidden="true">›</span></a><a href="#/about">About this app<span aria-hidden="true">›</span></a></nav>`);
  return () => {
    keepFolds(room, mind);
    const box = room.querySelector("#pareto"), line = room.querySelector("#line"), example = d.defect_types.find((x) => x.name === first.name);
    const open = (mark) => go("wafers", { answer: mark.dataset.type, sort: "sure" });
    const draw = () => {
      put(box, isPhone() ? rows(defects) : pareto(defects, box.clientWidth));
      put(line, "");
      arrowKeys(box, "g[data-type]");
      drawMap(room.querySelector("#first"), { ...example, cells: unpack(example.cells) });
      drawAll(room.querySelector(".types"), d.defect_types);
    };
    draw();
    chartMarks(box, line, "g[data-type]", open, (m) => `See the ${typeName(m.dataset.type)} wafers`);
    box.addEventListener("keydown", (e) => { const m = e.key === "Enter" && e.target.closest("g[data-type]"); if (m) open(m); });
    return draw;
  };
}

/** The lot with the largest share first. With the same share, the lot with more failed dies. */
export const worstFirst = (lots) => [...lots].sort((a, b) => b.rate - a.rate || b.fail_rate - a.fail_rate);

function table(defects) {
  const all = defects.reduce((s, x) => s + x.wafers, 0), dies = defects.reduce((s, x) => s + x.failed_dies, 0);
  let sum = 0;
  return defects.map((x) => {
    sum += x.wafers;
    return html`<tr><td>${type(x.name)}</td><td class="r">${count(x.wafers)}</td><td class="r">${percent(x.wafers / all)}</td><td class="r">${percent(sum / all)}</td><td class="r">${count(x.needs_check)}</td><td class="r">${percent(x.fail_rate)}</td><td class="r">${percent(x.failed_dies / dies)}</td></tr>`;
  });
}

/** The same numbers as lines for a phone. */
function rows(defects) {
  return html`<ul class="rows">${defects.map((x) => html`<li><a href="#/wafers?answer=${x.name}&amp;sort=sure"><span class="type">${icon(x.name)}</span><span class="name">${typeName(x.name)}</span>
    <span class="track"><i style="width:${(x.wafers / defects[0].wafers * 100).toFixed(1)}%"></i></span><span class="number">${count(x.wafers)}<span class="sr"> wafers</span></span></a></li>`)}</ul>`;
}

/** The name under a bar. If the bars are close together, "Edge-Ring" gets two lines. */
const name = (text, x, y, room) => (room < 72 && text.includes("-")
  ? html`<text x="${x}" y="${y}" text-anchor="middle">${text.split("-")[0]}-<tspan x="${x}" dy="15">${text.split("-")[1]}</tspan></text>` : html`<text x="${x}" y="${y}" text-anchor="middle">${text}</text>`);

function pareto(defects, width) {
  const W = Math.max(320, width), H = 300, left = 44, right = 12, top = 24, bottom = 40;
  const all = defects.reduce((s, x) => s + x.wafers, 0);
  const step = (W - left - right) / defects.length, bar = Math.min(56, step * 0.62);
  const y = (v) => top + (H - top - bottom) * (1 - v);
  let sum = 0;
  const points = [];
  const marks = defects.map((x, i) => {
    const share = x.wafers / all, cx = left + step * (i + 0.5);
    sum += share;
    points.push([cx, y(sum), sum]);
    const h = y(0) - y(share), r = Math.min(4, h);
    return html`<g data-type="${x.name}" role="link" aria-label="${typeName(x.name)}: ${some(x.wafers, "wafer")}, ${percent(share)} of the wafers with a defect" data-tip="${typeName(x.name)}: ${some(x.wafers, "wafer")}\n${percent(share)} of the wafers with a defect\n${count(x.needs_check)} need a human check">
      <rect class="hit" x="${cx - step / 2}" y="${top}" width="${step}" height="${H - top - bottom}"/>
      <path d="M${cx - bar / 2} ${y(0)}v${-(h - r)}q0 ${-r} ${r} ${-r}h${bar - 2 * r}q${r} 0 ${r} ${r}v${h - r}z" fill="#c9400b"/>
      ${i ? html`<text x="${cx}" y="${y(share) - 6}" text-anchor="middle">${share < 0.01 ? "<1%" : percent(share, 0)}</text>` : ""}
      ${name(typeName(x.name), cx, H - bottom + 18, step)}</g>`;
  });
  return html`<svg class="chart" viewBox="0 0 ${W} ${H}" role="group" aria-label="Pareto chart of defect patterns">
    ${[0, 0.25, 0.5, 0.75, 1].map((v) => html`<line x1="${left}" x2="${W - right}" y1="${y(v)}" y2="${y(v)}" stroke="#d5dde1"/><text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${v * 100}%</text>`)}
    ${marks}
    <polyline points="${points.map((p) => `${p[0]},${p[1]}`).join(" ")}" fill="none" stroke="#17242b" stroke-width="2" pointer-events="none"/>
    ${points.map((p, i) => html`<circle cx="${p[0]}" cy="${p[1]}" r="4" fill="#17242b" stroke="#fff" stroke-width="2" pointer-events="none"/>${i === 0 || i === 2 ? html`<text class="strong" x="${p[0] - 8}" y="${p[1] - 8}" text-anchor="end" pointer-events="none">${percent(p[2], 0)}</text>` : ""}`)}</svg>`;
}
