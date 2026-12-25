// The model inside the phone. The same steps as wafer/images.py and wafer/inference.py. A test compares the answers.
const CLASSES = ["none", "Center", "Donut", "Edge-Loc", "Edge-Ring", "Loc", "Near-full", "Random", "Scratch"];
const FAIL = 2;

/** Load the network. runtime and glue: the addresses of the two script files of ONNX Runtime. */
export async function start({ model, wasm, runtime, glue, settings }) {
  const ort = await import(runtime);
  Object.assign(ort.env.wasm, { numThreads: 1, wasmBinary: wasm, wasmPaths: { mjs: glue } });
  const session = await ort.InferenceSession.create(new Uint8Array(model), { executionProviders: ["wasm"] });
  return async ({ cells, rows, cols }) => {
    const size = settings.size, x = new ort.Tensor("float32", toInput(resize(cells, rows, cols, size)), [1, 2, size, size]);
    const { logits, evidence } = await session.run({ wafer: x });
    return answer(logits.data, evidence.data, settings);
  };
}

/** Nearest-neighbour resize. No failed die is lost when a big map gets smaller. */
function resize(cells, rows, cols, size) {
  const out = new Uint8Array(size * size), from = (i, n) => Math.floor((i + 0.5) * n / size);
  for (let r = 0; r < size; r++) for (let c = 0; c < size; c++) out[r * size + c] = cells[from(r, rows) * cols + from(c, cols)];
  if (rows > size || cols > size) {
    cells.forEach((v, i) => {
      if (v === FAIL) out[Math.floor((Math.floor(i / cols) + 0.5) * size / rows) * size + Math.floor((i % cols + 0.5) * size / cols)] = FAIL;
    });
  }
  return out;
}

/** Two on/off layers: die present, die failed. */
function toInput(picture) {
  const n = picture.length, x = new Float32Array(2 * n);
  picture.forEach((v, i) => { x[i] = v > 0 ? 1 : 0; x[n + i] = v === FAIL ? 1 : 0; });
  return x;
}

function answer(logits, evidence, { temperature, limits }) {
  const z = Array.from(logits, (v) => v / temperature), top = Math.max(...z);
  const e = z.map((v) => Math.exp(v - top)), sum = e.reduce((a, b) => a + b, 0), p = e.map((v) => v / sum);
  const k = p.indexOf(Math.max(...p)), n = evidence.length / CLASSES.length, side = Math.sqrt(n);
  const part = Array.from(evidence.subarray(k * n, (k + 1) * n)), sorted = [...part].sort((a, b) => a - b);
  const middle = (sorted[n / 2 - 1] + sorted[n / 2]) / 2, above = part.map((v) => Math.max(v - middle, 0)), high = Math.max(...above);
  const heat = above.map((v) => (high > 0 ? Math.round(v / high * 1000) / 1000 : 0));
  return { answer: CLASSES[k], confidence: p[k], needs_check: p[k] < limits[k ? "defect" : "none"],
           probabilities: Object.fromEntries(CLASSES.map((c, i) => [c, p[i]])),
           heat: Array.from({ length: side }, (_, r) => heat.slice(r * side, (r + 1) * side)) };
}
