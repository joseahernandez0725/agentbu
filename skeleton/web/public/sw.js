// Minimal service worker: makes the app installable and caches the app shell.
// Real offline behavior and API caching are out of scope for project setup.
const CACHE = "contentbu-shell-v1";
const SHELL = ["/", "/manifest.json"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET" || new URL(request.url).pathname.startsWith("/api")) return;
  // Network first, fall back to cache for offline shell loads.
  event.respondWith(fetch(request).catch(() => caches.match(request).then((r) => r || caches.match("/"))));
});
