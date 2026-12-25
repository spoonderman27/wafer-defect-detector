// Draw a defect and see the answer change, guess the pattern of a real wafer, or open a map from a file.
import { api } from "./source.js";
import { bars, CLASSES, drawMap, html, icon, pack, put, saveFile, sure, toast, type, typeName, unpack } from "./core.js";

const N = 39;
const SMALL_NOISE = 0.06;

function emptyWafer(noise) {
  const cells = new Uint8Array(N * N);
  for (let r = 0; r < N; r++) for (let c = 0; c < N; c++) {
    if (Math.hypot(r + 0.5 - N / 2, c + 0.5 - N / 2) <= N / 2) cells[r * N + c] = Math.random() < noise ? 2 : 1;
  }
  return { cells, rows: N, cols: N };
}

// Examples are drawn with simple rules. u and v go from -1 to 1, r is the distance from the middle.
const EXAMPLES = {
  none: () => 0,
  Center: (u, v, r) => (r < 0.3 ? 0.9 : 0),
  Donut: (u, v, r) => (r > 0.3 && r < 0.62 ? 0.75 : 0),
  "Edge-Loc": (u, v, r) => (r > 0.78 && Math.atan2(v, u) > -1.2 && Math.atan2(v, u) < -0.1 ? 0.9 : 0),
  "Edge-Ring": (u, v, r) => (r > 0.9 ? 0.9 : 0),
  Loc: (u, v) => (Math.hypot(u - 0.35, v - 0.3) < 0.2 ? 0.9 : 0),
  "Near-full": () => 0.93,
  Random: () => 0.45,
  Scratch: (u, v) => (Math.abs(v - 0.9 * u + 0.12 - 0.25 * u * u) < 0.05 && u > -0.6 && u < 0.45 ? 1 : 0),
};
function example(name) {
  const w = emptyWafer(SMALL_NOISE);
  for (let r = 0; r < N; r++) for (let c = 0; c < N; c++) {
    const u = (c + 0.5) / N * 2 - 1, v = (r + 0.5) / N * 2 - 1;
    if (w.cells[r * N + c] && Math.random() < EXAMPLES[name](u, v, Math.hypot(u, v))) w.cells[r * N + c] = 2;
  }
  return w;
}

/** Read a map from a text file: one line for each row of dies, 0 = no die, 1 = good, 2 = failed. */
export function readMap(text) {
  const lines = text.replace(/^\ufeff/, "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  const rows = lines.map((l) => (/[,;\s]/.test(l) ? l.split(/[,;\s]+/).filter((v) => v !== "") : [...l]));
  if (rows.length < 10 || rows.length > 220) throw new Error(`The file has ${rows.length} rows. A map needs 10 to 220 rows, one row of dies in each line.`);
  const cols = rows[0].length, odd = rows.findIndex((r) => r.length !== cols);
  if (odd >= 0) throw new Error(`Line ${odd + 1} has ${rows[odd].length} values, but line 1 has ${cols}. All lines need the same number.`);
  if (cols < 10 || cols > 220) throw new Error(`Each line has ${cols} values. A map needs 10 to 220 values in each line.`);
  const wrong = rows.flat().find((v) => !["0", "1", "2"].includes(v));
  if (wrong != null) throw new Error(`The file has the value “${wrong.slice(0, 12)}”. Only 0 (no die), 1 (good) and 2 (failed) are possible.`);
  const cells = Uint8Array.from(rows.flat(), Number);
  if (!cells.some(Boolean)) throw new Error("The map has no dies, only 0.");
  return { cells, rows: rows.length, cols };
}

export default async function tryIt(room, query, { mind }) {
  put(room, html`
    <p class="lead wide">Draw failed dies on the wafer and see the answer change. Or load a real test wafer, and guess before the model does.</p>
    <section class="card try-grid">
      <canvas class="map" id="board" tabindex="0" role="application" aria-label="Wafer to draw on. Arrow keys move, space marks a die as failed, delete makes it good again."></canvas>
      <div id="out" aria-live="polite"></div>
      <div class="tools" data-free>
        <div class="switch" role="group" aria-label="Tool"><button data-tool="draw" aria-pressed="true">Draw</button><button data-tool="erase" aria-pressed="false">Erase</button></div>
        <div class="switch" role="group" aria-label="Line width"><button data-size="1" aria-pressed="false">Thin</button><button data-size="3" aria-pressed="true">Medium</button><button data-size="5" aria-pressed="false">Thick</button></div>
        <button id="undo" disabled>Undo</button></div>
      <div class="start">
        <h3>Start with</h3>
        <div class="buttons"><button id="empty">Empty wafer</button><button id="load">Real wafer</button><button id="real" class="main">Guess a real wafer</button></div>
        <label class="example">An example, drawn by simple rules<select id="example"><option value="">Choose a pattern</option>${CLASSES.map((c) => html`<option value="${c}">${typeName(c)}</option>`)}</select></label></div>
      <div id="bars"></div>
      <p class="small soft wide" id="keys">Draw with the mouse. Keyboard: arrow keys move, space draws, delete erases.</p>
    </section>
    <details class="card fold"><summary><h2>Open or save a map as a file</h2></summary><div class="inside">
      <p>The file is a plain text or CSV file. Each line is one row of dies: <strong>0</strong> = no die, <strong>1</strong> = good, <strong>2</strong> = failed. The map can have 10 to 220 rows and columns.</p>
      <div class="buttons after"><label class="button">Open a file<input type="file" id="file" class="sr" accept=".csv,.txt,text/csv,text/plain"></label><button id="save">Save this wafer</button></div>
      <p class="small soft">The file is read only on this device. The model learned from one public dataset. Nobody has tested it on maps from another product, so do not trust the answer without a check.</p></div></details>
    <details class="card fold"><summary><h2>Good to know</h2></summary><div class="inside"><ul class="notes">
      <li>Real wafers always have some failed dies without a pattern. So the empty wafer also starts with a few (about ${SMALL_NOISE * 100}%).</li>
      <li>A drawing is not a real wafer. The answer can be less reliable than on test wafers.</li>
      <li>If you draw two patterns, the model names only one, and it can still be very sure.</li></ul></div></details>`);

  const board = room.querySelector("#board"), out = room.querySelector("#out"), chances = room.querySelector("#bars"), undo = room.querySelector("#undo");
  const saved = mind.get("wafer", null);
  let wafer = saved ? { ...saved, cells: unpack(saved.cells) } : emptyWafer(SMALL_NOISE), before = [];
  let tool = "draw", size = 3, cursor = null, guess = null, last = null, busy = false, again = false;
  const score = { you: 0, model: 0, rounds: 0 };

  const paint = () => {
    room.querySelectorAll("[data-free]").forEach((x) => { x.hidden = Boolean(guess); });
    room.querySelector("#keys").hidden = Boolean(guess);
    board.classList.toggle("still", Boolean(guess));
    undo.disabled = !before.length;
    drawMap(board, wafer);
    if (cursor && document.activeElement === board) {
      const g = board.getContext("2d"), w = board.width / wafer.cols, h = board.height / wafer.rows;
      for (const [colour, wide] of [["#fff", 7], ["#1f6f9f", 3]]) {
        g.strokeStyle = colour; g.lineWidth = wide;
        g.strokeRect(cursor[1] * w, cursor[0] * h, w, h);
      }
    }
  };
  const keep = () => mind.set("wafer", { rows: wafer.rows, cols: wafer.cols, cells: pack(wafer.cells) });
  const ask = async () => {
    if (guess) return;
    if (busy) { again = true; return; }
    busy = true;
    try {
      const a = await api("predict", { method: "POST", body: { rows: wafer.rows, cols: wafer.cols, cells: pack(wafer.cells) } });
      if (!guess) {
        put(out, html`<p class="answer">${icon(a.answer)}<span>${typeName(a.answer)}<small>${sure(a.confidence)} confident</small></span></p>
          <p class="soft">${a.needs_check ? "Not sure enough. A person should check this one." : "Sure enough to go on without a check."}</p>`);
        put(chances, html`<h3>Confidence for each pattern</h3>${bars(a.probabilities, true)}`);
      }
    } catch (e) {
      put(out, html`<p role="alert">${e.message}</p><button id="retry">Try again</button>`);
    }
    busy = false;
    if (again) { again = false; ask(); }
  };
  const remember = () => { before.push(wafer.cells.slice()); if (before.length > 40) before.shift(); };
  const mark = (r, c) => {
    const reach = (size - 1) / 2 + 0.3;
    for (let y = Math.floor(r - reach); y <= Math.ceil(r + reach); y++) for (let x = Math.floor(c - reach); x <= Math.ceil(c + reach); x++) {
      if (y < 0 || x < 0 || y >= wafer.rows || x >= wafer.cols || Math.hypot(y - r, x - c) > reach) continue;
      const i = y * wafer.cols + x;
      if (wafer.cells[i]) wafer.cells[i] = tool === "draw" ? 2 : 1;
    }
  };
  const place = (e) => {
    const b = board.getBoundingClientRect();
    return [Math.floor((e.clientY - b.top) / b.height * wafer.rows), Math.floor((e.clientX - b.left) / b.width * wafer.cols)];
  };
  const line = (a, b) => {
    const n = Math.max(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1]), 1);
    for (let i = 0; i <= n; i++) mark(Math.round(a[0] + (b[0] - a[0]) * i / n), Math.round(a[1] + (b[1] - a[1]) * i / n));
  };
  board.addEventListener("pointerdown", (e) => {
    if (guess || last || !e.isPrimary) return;
    board.setPointerCapture(e.pointerId);
    remember();
    cursor = null; last = place(e); mark(...last); paint(); ask();
  });
  board.addEventListener("pointermove", (e) => {
    if (!last || !e.isPrimary) return;
    const p = place(e);
    line(last, p); last = p; paint(); ask();
  });
  const stop = () => { if (last) keep(); last = null; };
  board.addEventListener("pointerup", stop);
  board.addEventListener("pointercancel", stop);
  board.addEventListener("keydown", (e) => {
    const move = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[e.key];
    if (guess || !(move || [" ", "Delete", "Backspace"].includes(e.key))) return;
    e.preventDefault();
    cursor ??= [Math.floor(wafer.rows / 2), Math.floor(wafer.cols / 2)];
    if (move) cursor = [Math.min(wafer.rows - 1, Math.max(0, cursor[0] + move[0])), Math.min(wafer.cols - 1, Math.max(0, cursor[1] + move[1]))];
    else {
      const chosen = tool;
      remember();
      if (e.key !== " ") tool = "erase";
      mark(...cursor);
      tool = chosen;
      keep();
      ask();
    }
    paint();
  });
  board.addEventListener("focus", paint);
  board.addEventListener("blur", paint);

  // The buttons can be below the wafer, so go back up to it.
  const toBoard = () => { if (board.getBoundingClientRect().top < 0) board.scrollIntoView({ block: "nearest" }); };
  const load = (w) => { guess = null; before = []; wafer = w; cursor = null; keep(); paint(); ask(); toBoard(); };
  const startGuess = async () => {
    try {
      const w = await api("random");
      guess = w;
      before = [];
      wafer = { cells: unpack(w.cells), rows: w.rows, cols: w.cols };
      cursor = null;
      paint();
      put(chances, "");
      put(out, html`<h2>Which pattern do you see?</h2><p class="soft">A real wafer of the test. The model has not told its answer yet.</p>
        <div class="choices">${CLASSES.map((c) => html`<button data-guess="${c}">${icon(c)}<span>${typeName(c)}</span></button>`)}</div>`);
      out.querySelector("button").focus({ preventScroll: true });
      toBoard();
    } catch (e) {
      put(out, html`<p role="alert">${e.message}</p>`);
    }
  };
  const showGuess = async (mine) => {
    const id = guess.wafer_id;
    out.querySelectorAll("button").forEach((x) => { x.disabled = true; });
    try {
      const w = await api(`wafers/${id}`);
      guess = null;
      paint();
      score.rounds += 1;
      score.you += mine === w.label;
      score.model += w.answer === w.label;
      put(out, html`<h2>Label: ${typeName(w.label)}</h2>
        <ul class="compare"><li>${icon(mine)}<span>You: <strong>${typeName(mine)}</strong></span><span>${mine === w.label ? "✓ same" : "✕ different"}</span></li>
          <li>${icon(w.answer)}<span>Model: <strong>${typeName(w.answer)}</strong>, ${sure(w.confidence, 0)}</span><span>${w.answer === w.label ? "✓ same" : "✕ different"}</span></li></ul>
        <p class="soft">After ${score.rounds} ${score.rounds === 1 ? "wafer" : "wafers"}: you ${score.you}, model ${score.model}. The label is what an expert wrote. Experts can also be wrong.</p>
        <div class="buttons after"><button class="main big" id="next-guess">Next wafer</button><button data-open="${id}">Details</button></div>`);
      put(chances, html`<h3>Confidence for each pattern</h3>${bars(w.probabilities, true)}`);
      out.querySelector("#next-guess").focus({ preventScroll: true });
    } catch (err) {
      put(out, html`<p role="alert">${err.message}</p><button id="next-guess">Try another wafer</button>`);
    }
  };
  room.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.tool || b.dataset.size) {
      if (b.dataset.tool) tool = b.dataset.tool; else size = Number(b.dataset.size);
      room.querySelectorAll(`[data-${b.dataset.tool ? "tool" : "size"}]`).forEach((x) => x.setAttribute("aria-pressed", x === b));
    } else if (b === undo) { wafer.cells = before.pop(); keep(); paint(); ask(); }
    else if (b.id === "empty") load(emptyWafer(SMALL_NOISE));
    else if (b.id === "load") {
      try { const w = await api("random"); load({ cells: unpack(w.cells), rows: w.rows, cols: w.cols }); } catch (err) { toast(err.message); }
    } else if (b.id === "real" || b.id === "next-guess") startGuess();
    else if (b.id === "retry") ask();
    else if (b.dataset.guess && guess) showGuess(b.dataset.guess);
    else if (b.id === "save") {
      const rows = Array.from({ length: wafer.rows }, (_, r) => [...wafer.cells.subarray(r * wafer.cols, (r + 1) * wafer.cols)].join(","));
      saveFile("wafer_map.csv", `${rows.join("\r\n")}\r\n`).catch((err) => toast(err.message));
    }
  });
  room.querySelector("#example").addEventListener("change", (e) => { if (e.target.value) load(example(e.target.value)); e.target.value = ""; });
  room.querySelector("#file").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    try {
      if (file.size > 2_000_000) throw new Error("This file is too large for a wafer map.");
      load(readMap(await file.text()));
      toast(`${file.name} is open.`);
    } catch (err) { toast(err.message, 7000); }
  });
  return () => { paint(); ask(); return paint; };
}
