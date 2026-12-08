const SHELL_CACHE = "omnihan-shell-v0.5.0";
const FONT_CACHE = "omnihan-fonts-v1";
const PRECACHE_URLS = [
  "/",
  "/manifest.json",
  "/static/styles.css",
  "/static/app.js",
  "/static/icons/favicon.svg",
  "/static/icons/icon-192.png",
  "/static/icons/apple-touch-icon.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(SHELL_CACHE)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((k) => k !== SHELL_CACHE && k !== FONT_CACHE)
            .map((k) => caches.delete(k))
        )
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Never cache dynamic or authenticated API endpoints
  if (url.pathname.startsWith("/api/")) return;

  // Fonts & static icons: Cache-First (immutable font binaries save mobile bandwidth)
  if (url.pathname.startsWith("/fonts/") || url.pathname.startsWith("/static/icons/")) {
    event.respondWith(
      caches.open(FONT_CACHE).then(async (cache) => {
        const hit = await cache.match(req);
        if (hit) return hit;
        const resp = await fetch(req);
        if (resp && resp.status === 200) {
          cache.put(req, resp.clone());
        }
        return resp;
      })
    );
    return;
  }

  // App shell (HTML/CSS/JS/manifest): Network-First so new deployments apply immediately
  event.respondWith(
    fetch(req)
      .then((resp) => {
        if (resp && resp.status === 200) {
          const copy = resp.clone();
          caches.open(SHELL_CACHE).then((cache) => cache.put(req, copy));
        }
        return resp;
      })
      .catch(() => caches.match(req).then((hit) => hit || caches.match("/")))
  );
});
