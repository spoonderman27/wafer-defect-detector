import { api } from "./source.js";
import { day, html, percent, put, some } from "./core.js";

/** A QR code. rows: one text for each line, 1 is a dark square. */
function qr(rows) {
  const n = rows.length + 8, dark = rows.flatMap((row, y) => [...row].map((v, x) => (v === "1" ? `M${x + 4} ${y + 4}h1v1h-1z` : ""))).join("");
  return html`<svg class="qr" viewBox="0 0 ${n} ${n}" role="img" aria-label="QR code with the address" shape-rendering="crispEdges"><rect width="${n}" height="${n}" fill="#fff"/><path d="${dark}"/></svg>`;
}

export default async function about(room) {
  const d = await api("about"), kept = Boolean((await navigator.serviceWorker?.getRegistration().catch(() => null))?.active);
  put(room, html`
    <section class="card"><h2>What is this?</h2>
      <p>A personal learning project. A computer model looks at wafer maps (which chips on a wafer passed or failed their test) and names the defect pattern. If it is not sure, a person checks the wafer.</p>
      <p>The wafers come from the public dataset WM-811K (Wu, Jang and Chen, 2015). They are real wafers from real chip production. No company gave data for this project. The code was written with the AI tool Claude Code.</p>
      <p>Everything runs on this ${d.phone_app ? "device" : "computer"}. No data is sent to anybody.</p></section>
    <section class="card"><h2>Which model gives the answers?</h2>
      <dl class="facts"><dt>Model</dt><dd>${d.model}, version ${d.version}</dd><dt>Tested on</dt><dd>${day(d.date)}</dd><dt>Fingerprint</dt><dd><code>${d.fingerprint}</code> <span class="soft small">(it changes if the model file changes)</span></dd>
        <dt>A person checks</dt><dd>“No pattern” below ${percent(d.limits.none)} confidence, a named defect below ${percent(d.limits.defect, 0)}</dd></dl>
      <div class="buttons after"><button id="test">Test the model now</button></div><p id="result" role="status"></p></section>
    ${d.phone_app ? html`
    <section class="card"><h2>This app on your device</h2>
      <ul class="notes"><li>${kept ? "It works without internet." : html`<strong>It is not saved on this device yet, so it still needs internet.</strong> Close it, open it again with internet and wait until it is saved.`} All ${some(d.wafers, "wafer")} and the model are inside the app.</li>
        <li id="storage">Your checks are saved only on this device. If you delete the app, they are gone. Save them as a CSV file first.</li>
        ${matchMedia("(display-mode: standalone)").matches ? "" : html`<li>To put it on the Home Screen of an iPhone: in Safari, tap Share, then “Add to Home Screen”. Leave “Open as Web App” on and tap “Add”. Then open it once while you have internet, because it saves everything again.</li>`}</ul></section>`
    : html`
    <section class="card ${d.address ? "first" : ""}" id="iphone"><h2>${d.address ? "Open it on your iPhone" : "Use it on an iPhone"}</h2>
      ${d.address ? html`<div class="code">${qr(d.code)}<div><ol class="notes"><li>The iPhone must be in the same Wi-Fi as this computer.</li><li>Open the Camera, point it at the code and tap the link.</li><li>If you like, tap Share, then “Add to Home Screen”.</li></ol>
        <p>The address is <strong>${d.address}</strong></p></div></div>
      <p class="soft">It works while this computer is on and the black window is open. There is no password: every device in this Wi-Fi can open it, and can also change or delete your checks. So use it only at home.</p>
      <h3>The iPhone shows nothing?</h3>
      <p>Then Windows or the Wi-Fi blocks it. In Windows, open Settings, Network &amp; internet, Wi-Fi, the name of your Wi-Fi, and choose “Private network”. Do this only at home. A school or company Wi-Fi often blocks it always.</p>` : html`
      <h3>Way 1: in the same Wi-Fi</h3>
      <p>On this computer, close this dashboard and double-click “Open on iPhone.cmd”. It shows a code for the camera of the iPhone. It works only while the computer is on.</p>`}
      <h3>${d.address ? "Without the computer" : "Way 2: as an app that works without the computer"}</h3>
      <p>The folder “phone_app” is a complete small website with all wafers and the model inside. Put it on a web space with https. README.md shows two free ways. Then open its address in Safari, tap Share, then “Add to Home Screen”, then “Add”.</p>
      <p class="soft">After the first start it works without internet. It was tested in the Safari engine (WebKit) on a computer, not on a real iPhone.</p></section>`}`);
  room.querySelector("#test").addEventListener("click", async (e) => {
    const box = room.querySelector("#result");
    e.target.disabled = true;
    box.textContent = "The model looks at 20 wafers again.";
    try {
      const t = await api("selftest");
      box.textContent = t.same === t.wafers ? `✓ Good. All ${t.wafers} answers are the same as the saved ones. One wafer takes about ${Math.max(1, Math.round(t.milliseconds))} ms (1,000 ms = 1 second).` : `✕ Problem: ${t.wafers - t.same} of ${t.wafers} answers are different from the saved ones. Do not use the answers on this device.`;
    } catch (err) { box.textContent = err.message; }
    e.target.disabled = false;
  });
}
