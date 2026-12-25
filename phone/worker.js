// Runs the model next to the page, so that drawing stays smooth.
import { start } from "./engine.js";

let model;
addEventListener("message", async ({ data: { id, load, map } }) => {
  try {
    if (load) model = start(load);
    const run = await model;
    postMessage({ id, result: map ? await run(map) : true });
  } catch (e) {
    postMessage({ id, error: String(e?.message ?? e) });
  }
});
postMessage({ id: "hello" });
