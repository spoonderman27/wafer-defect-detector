// One lot: all its wafers in the order of their place, on top of each other, and what they have in common.
import { api } from "./source.js";
import { copyText, count, csv, drawAll, drawStack, fold, html, keepFolds, percent, put, saveFile, some, sure, toast, type, typeName, unpack } from "./core.js";

export default async function lot(room, query, { head, mind }) {
  const d = await api(`lots/${encodeURIComponent(query.get("name") ?? "")}`);
  head(d.lot);
  const items = d.items, n = d.wafers, rate = d.defects / n, unusual = rate > d.upper || d.defects === n, top = d.top_type === "none" ? null : d.top_type;
  const answers = Object.entries(items.reduce((s, w) => ({ ...s, [w.answer]: (s[w.answer] ?? 0) + 1 }), {})).sort((a, b) => b[1] - a[1]);
  const pile = stack(items), zones = where(pile), shared = d.same_places > d.usual_places && d.same_places > 3 * d.same_places_by_luck, part = d.part_same_places > 3 * d.part_same_places_by_luck && d.part_same_places >= 5;
  const labelled = items.filter((w) => w.label), same = labelled.filter((w) => w.is_right).length;
  const placesText = `${count(d.same_places)} of ${count(d.places)} die places fail on at least ${d.most} of the ${d.stacked} wafers.`;
  const change = d.change_after && `Before and at place ${d.change_after}, ${d.before_defects} of ${d.before_wafers} wafers have a defect pattern. After it, ${d.after_defects} of ${d.after_wafers}.`;
  const second = d.odd_wafers && `${typeName(top)} is on ${d.odd_defects} of ${d.odd_wafers} wafers with an odd place, and on ${d.even_defects} of ${d.even_wafers} with an even place.`;
  const again = d.repeat_of ? [d.repeat_of] : d.repeated_as.length ? d.repeated_as : null, links = again?.map((l, i) => html`${i ? ", " : ""}<a href="#/lot?name=${l}">${l}</a>`);
  const text = [`Lot ${d.lot.slice(3)}: ${d.defects} of ${n} wafers have a defect pattern (${percent(rate, 0)}). The limit is ${percent(d.upper, 0)}.`,
    top && `Most common: ${typeName(top)} (${answers.find(([c]) => c === top)[1]} wafers).`, placesText, change, second,
    d.needs_check > 0 && `${some(d.needs_check, "wafer")} ${d.needs_check === 1 ? "needs" : "need"} a check by a person.`,
    again && `The same wafers are in the data under ${again.length > 1 ? "more numbers" : "another number"}: ${again.join(", ")}.`,
    "These are answers of a computer model. They are hints, not a proven cause."].filter(Boolean).join(" ");
  put(room, html`
    <p class="print-head">Wafer defect detector, report for ${d.lot}. The answers come from a computer model. They are hints, not a proven cause.</p>
    <section class="card lot-top">
      <div><h2>${d.defects} of ${n} wafers have a defect pattern (${percent(rate, 0)})</h2>
        <p class="soft">${unusual ? html`<strong>Above the limit</strong> of ${percent(d.upper, 0)} for this size.` : html`Inside the limit of ${percent(d.upper, 0)} for this size.`} The average lot has ${percent(d.average, 0)}.</p>
        <div class="answers" role="group" aria-label="Show the wafers of one pattern">${answers.map(([c, k]) => html`<button data-only="${c}" aria-pressed="false">${type(c)}<strong>${k}</strong></button>`)}</div></div>
      <figure class="lot-pile"><canvas class="map" id="pile" role="img" aria-label="All wafers of the lot on top of each other"></canvas>
        <figcaption><strong>All ${d.stacked} wafers on top of each other.</strong> Dark places fail on many wafers.${d.stacked < n ? " The others have another map size." : ""}<span class="shades" aria-hidden="true"><span>0%</span><i></i><span>100%</span></span></figcaption></figure>
      <div>
        ${change ? html`<p class="result"><strong>The lot changes after place ${d.change_after}.</strong> ${change} Ask what was different from this wafer on.</p>` : ""}
        ${second ? html`<p class="result"><strong>Every second wafer is different.</strong> ${second} Some tools have two chambers, and every second wafer goes into the same one. Ask which tools of this lot work like that.</p>` : ""}
        <p><strong>${placesText}</strong> If the failed dies were spread by luck, it would be about ${d.same_places_by_luck < 0.5 ? "0" : count(Math.round(d.same_places_by_luck))}. In 19 of 20 normal lots it is ${d.usual_places} or less.${!shared ? (top && unusual ? " A low number does not mean that there is no shared problem: the shape can move a little from wafer to wafer, or start later in the lot." : "") : unusual ? " So these wafers probably share one problem." : " So they may share something, but 1 of 20 normal lots is like this."}</p>
        ${part ? html`<p><strong>In the part with the defects, ${count(d.part_same_places)} places fail on at least ${d.part_most} of the ${d.part_stacked} wafers.</strong> By luck it would be about ${d.part_same_places_by_luck < 0.5 ? "0" : count(Math.round(d.part_same_places_by_luck))}.</p>` : ""}
        <p>Failed dies: ${percent(zones[0], 0)} in the middle, ${percent(zones[1], 0)} between, ${percent(zones[2], 0)} at the edge.</p>
        ${again ? html`<p><strong>The same wafers are also ${links}.</strong> The maps are almost the same, so maybe the wafers were tested again. ${d.repeat_of ? "Only the other lot is in the list of lots." : "They count only once in the list of lots."}</p>` : ""}
        <p class="soft">${labelled.length ? `${labelled.length === n ? `All ${n}` : `${labelled.length} of the ${n}`} wafers have an expert label. For ${same} of them, the answer is the same as the label.` : "No wafer here has an expert label."}</p>
        <div class="buttons">${d.needs_check ? html`<a class="button main" href="#/check?lot=${d.lot}">Check ${some(d.needs_check, "unsure wafer")}</a>` : ""}<button id="copy">Copy text for a colleague</button><button id="csv">Save the wafers (CSV)</button><button id="print" class="wide">Print this page</button></div></div>
    </section>
    <section class="card"><h2>All wafers in their order</h2><p class="soft">The number is the place in the lot, from 1 to 25. Open a wafer to see it large.</p>
      <ol class="places">${places(items).map((w, i) => (w ? html`<li><button class="tile" data-open="${w.wafer_id}" data-type="${w.answer}"><canvas class="map" data-i="${items.indexOf(w)}" role="img" aria-label="Wafer map"></canvas>
        <span class="place">${w.place}</span><strong>${typeName(w.answer)}</strong><span class="small number">${sure(w.confidence, 0)}${w.needs_check ? ", check" : ""}</span></button></li>` : html`<li class="gap"><span class="place">${i + 1}</span><span class="small">no map</span></li>`))}</ol></section>
    ${fold("plan", "What can I do now?", html`<p class="soft">An example of a plan. It is not from a real factory.</p><ol class="notes">
      <li><strong>Is it real?</strong> Test some of the wafers again. A bad test can also make a pattern.</li>
      <li><strong>Which wafers?</strong> All of them, every second one, or all after one place? This says what kind of problem it can be.</li>
      <li><strong>What do they share?</strong> Compare the tools, chambers and material of the bad wafers with the good ones.${top ? html` For ${typeName(top)}, an idea where to start: ${d.first_look}` : ""}</li>
      <li><strong>Hold the lot</strong> until a responsible person decides: release it, test it again, or scrap it.</li>
      <li><strong>Write down</strong> the cause and what was changed. Close the case when the next lots are normal.</li></ol>`, false)}`);
  room.querySelector("#copy").addEventListener("click", () => copyText(text));
  room.querySelector("#print").addEventListener("click", () => print());
  room.querySelector("#csv").addEventListener("click", () => saveFile(`${d.lot}.csv`, csv(["place", "wafer_id", "answer", "confidence", "needs_check", "label", "dies", "failed_dies"],
    items.map((w) => [w.place, w.wafer_id, w.answer, w.confidence, w.needs_check, w.label, w.dies, w.failed_dies]))).catch((e) => toast(e.message)));
  // A click on a pattern makes all other wafers pale.
  const only = room.querySelector(".answers"), list = room.querySelector(".places");
  only.addEventListener("click", (e) => {
    const b = e.target.closest("[data-only]");
    if (!b) return;
    const on = b.getAttribute("aria-pressed") !== "true";
    only.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b && on));
    list.querySelectorAll("[data-type]").forEach((x) => x.classList.toggle("dim", on && x.dataset.type !== b.dataset.only));
  });
  return () => {
    keepFolds(room, mind);
    const draw = () => { drawStack(room.querySelector("#pile"), pile); drawAll(list, items); };
    draw();
    return draw;
  };
}

/** All places from 1 to the last one, also the empty ones. */
function places(items) {
  const last = Math.max(...items.map((w) => w.place)), at = new Map(items.map((w) => [w.place, w]));
  return Array.from({ length: last }, (_, i) => at.get(i + 1) ?? null);
}

/** All wafers with the most common map size on top of each other: on which share of them does each place fail? */
function stack(items) {
  const sizes = {};
  for (const w of items) (sizes[`${w.rows}x${w.cols}`] ??= []).push(w);
  const use = Object.values(sizes).reduce((a, b) => (b.length > a.length ? b : a));
  const { rows, cols } = use[0], failed = new Float32Array(rows * cols), dies = new Float32Array(rows * cols);
  for (const w of use) unpack(w.cells).forEach((v, i) => { dies[i] += v > 0; failed[i] += v === 2; });
  return { rows, cols, share: failed.map((v, i) => (dies[i] ? v / dies[i] : -1)) };
}

/** Share of failed dies in the middle, between, and at the edge of the wafer. */
function where({ share, rows, cols }) {
  const zone = [[0, 0], [0, 0], [0, 0]];
  share.forEach((s, i) => {
    if (s < 0) return;
    const r = Math.hypot((Math.floor(i / cols) + 0.5) / rows * 2 - 1, (i % cols + 0.5) / cols * 2 - 1), z = zone[r < 0.4 ? 0 : r < 0.8 ? 1 : 2];
    z[0] += s;
    z[1] += 1;
  });
  return zone.map(([s, k]) => (k ? s / k : 0));
}
