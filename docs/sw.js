// Keeps the whole app in the phone, so that it starts without internet. scripts/13_phone_app.py fills in the list of files.
const FILES = {"": ["d4f888cffc39", 2024], "data/model-1.bin": ["3c8db0b43686", 4500000], "data/model-2.bin": ["812c3a01544b", 4500000], "data/model-3.bin": ["2f6c33155ee9", 4500000], "data/model-4.bin": ["3505248a6296", 4500000], "data/model-5.bin": ["7f0715f6330c", 2750008], "data/runtime.bin": ["c7c5cae3d83a", 3798999], "data/wafers.bin": ["5704e1849e09", 2731691], "static/app.webmanifest": ["9e27e0e91370", 582], "static/icon-180.png": ["214d6d7b8222", 16888], "static/icon-192.png": ["cb6b324cec30", 17129], "static/icon-512.png": ["bcb666e4b159", 25450], "static/icon.svg": ["d2096431ef93", 193], "static/js/about.js": ["38ca96dfc39f", 5225], "static/js/check.js": ["fe376cc2c8c9", 12191], "static/js/core.js": ["b1a550a71053", 13731], "static/js/engine.js": ["a54c28262c20", 2735], "static/js/find.js": ["4c51fb44f475", 2356], "static/js/ideas.js": ["770f17040e48", 3185], "static/js/lot.js": ["77adb709d18b", 9931], "static/js/lots.js": ["e71a3fe2a372", 11445], "static/js/main.js": ["b6c4af77a1db", 7585], "static/js/overview.js": ["eea391760663", 9534], "static/js/quality.js": ["a9b010710a6c", 15312], "static/js/source.js": ["95e295651ca4", 18915], "static/js/try.js": ["1c40318e7cd5", 14020], "static/js/wafer.js": ["a5a6ce6ff881", 6063], "static/js/wafers.js": ["e5f831885597", 5849], "static/js/words.js": ["677e4a5176a6", 4803], "static/js/worker.js": ["861ea9641427", 429], "static/lib/ort-wasm-simd-threaded.mjs": ["30ed0b5cd118", 24738], "static/lib/ort.wasm.min.mjs": ["c21d9c326d45", 53725], "static/style.css": ["cb1896e1f3f8", 30141]};       // address: [fingerprint, bytes]. The empty address is the page itself.
const NAME = "wafer-app";
const place = self.registration.scope;
const key = (path) => `${place}${path}?v=${FILES[path][0]}`;

self.addEventListener("install", (event) => event.waitUntil((async () => {
  const cache = await caches.open(NAME), total = Object.values(FILES).reduce((s, [, bytes]) => s + bytes, 0);
  let done = 0;
  for (const [path, [, bytes]] of Object.entries(FILES)) {
    if (!(await cache.match(key(path)))) {         // after an update, only the changed files are loaded again
      const answer = await fetch(place + path, { cache: "no-cache", signal: AbortSignal.timeout(120000) });
      if (!answer.ok) throw new Error(`${answer.status} ${path}`);
      await cache.put(key(path), answer);
    }
    done += bytes;
    for (const page of await self.clients.matchAll({ includeUncontrolled: true })) page.postMessage({ done, total });
  }
  for (const path of Object.keys(FILES)) if (!(await cache.match(key(path)))) throw new Error(`${path} was not saved`);      // some browsers drop files when there is no room
  await self.skipWaiting();
})()));

self.addEventListener("activate", (event) => event.waitUntil((async () => {
  const cache = await caches.open(NAME), keep = new Set(Object.keys(FILES).map(key));
  for (const request of await cache.keys()) if (!keep.has(request.url)) await cache.delete(request);
  await self.clients.claim();
})()));

self.addEventListener("fetch", (event) => {
  const { method, url } = event.request, path = url.startsWith(place) ? url.slice(place.length).split(/[?#]/)[0].replace(/^index\.html$/, "") : null;
  if (method !== "GET" || path == null || !(path in FILES)) return;
  event.respondWith(caches.open(NAME).then((cache) => cache.match(key(path))).then((saved) => saved ?? fetch(event.request)));
});
