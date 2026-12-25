// Keeps the whole app in the phone, so that it starts without internet. scripts/13_phone_app.py fills in the list of files.
const FILES = {};       // address: [fingerprint, bytes]. The empty address is the page itself.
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
