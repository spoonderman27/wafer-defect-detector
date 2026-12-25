import { api } from "./source.js";
import { html, put } from "./core.js";

const LEVEL = { High: 3, Medium: 2, Low: 1 };

export default async function ideas(room, query, { go }) {
  const d = await api("ideas");
  const f = { area: query.get("area") ?? "", tool: query.get("tool") ?? "", effort: query.get("effort") ?? "", sort: query.get("sort") ?? "value" };
  const unique = (k) => [...new Set(d.ideas.map((i) => i[k]))].sort();
  const pick = (name, list) => html`<select name="${name}">${list.map(([v, t]) => html`<option value="${v}" ${v === f[name] ? html`selected` : ""}>${t}</option>`)}</select>`;
  const list = d.ideas
    .filter((i) => (!f.area || i.area === f.area) && (!f.tool || i.tool === f.tool) && (!f.effort || i.effort === f.effort))
    .sort((a, b) => (f.sort === "effort" ? LEVEL[a.effort] - LEVEL[b.effort] || LEVEL[b.value] - LEVEL[a.value] : LEVEL[b.value] - LEVEL[a.value] || LEVEL[a.effort] - LEVEL[b.effort]) || a.id - b.id);
  put(room, html`
    <p class="lead">An example of an AI opportunity register: problems in quality work where AI may help, with a small first step for each.</p>
    <p class="result">${d.note} The same list is in docs/AI_opportunity_register.xlsx.</p>
    <section class="card"><form class="filters">
      <label>Area${pick("area", [["", "All areas"], ...unique("area").map((x) => [x, x])])}</label>
      <label>Tool${pick("tool", [["", "All tools"], ...unique("tool").map((x) => [x, x])])}</label>
      <label>Effort${pick("effort", [["", "All"], ["Low", "Low"], ["Medium", "Medium"], ["High", "High"]])}</label>
      <label>Order${pick("sort", [["value", "Highest value first"], ["effort", "Lowest effort first"]])}</label></form>
      <p class="soft small" role="status">${list.length} of ${d.ideas.length} ideas. Open one to see the first step, the risk and the source.</p>
      ${list.length ? html`<ul class="ideas">${list.map((i) => html`<li><details><summary><span><strong>${i.idea}</strong><span class="soft small">${i.area}, ${i.tool}. Value: ${i.value}, effort: ${i.effort}</span></span></summary>
        <dl class="facts"><dt>Problem</dt><dd>${i.problem}</dd><dt>First step</dt><dd>${i.first_step}</dd><dt>Risk</dt><dd>${i.risk}</dd><dt>Who uses it</dt><dd>${i.users}</dd><dt>Data needed</dt><dd>${i.data}</dd>
          <dt>Source</dt><dd><a href="${i.source}" target="_blank" rel="noopener noreferrer">${i.source_name}</a> (needs internet)</dd><dt>Evidence</dt><dd>${i.evidence}</dd></dl></details></li>`)}</ul>`
      : html`<h2>No idea fits these filters</h2><p class="soft">Try fewer filters.</p><button class="main" id="clear">Clear filters</button>`}
      <p class="small soft"><strong>8D</strong> is a problem report in 8 steps. <strong>FMEA</strong> is a table of what can fail and how to prevent it. <strong>Copilot</strong> is the AI assistant of Microsoft. A <strong>fab</strong> is a chip factory.</p></section>`);
  room.querySelector("form").addEventListener("change", (e) => {
    const v = Object.fromEntries(new FormData(e.currentTarget));
    if (v.sort === "value") delete v.sort;
    go("ideas", v);
  });
  room.querySelector("#clear")?.addEventListener("click", () => go("ideas"));
}
