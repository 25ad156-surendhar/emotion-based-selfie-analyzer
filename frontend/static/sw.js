/*
 * EmotionAI Service Worker (v3 — Optimized for Fast Mobile Navigation)
 * Caches ONLY public static UI assets using ignoreSearch so ?v= links hit cache instantly.
 * Lets HTML pages load natively (no SW wakeup latency on page changes).
 * NEVER caches private selfies (/uploads/), PDF reports (/reports/), or APIs (/api/).
 */

const CACHE_NAME = "emotionai-static-v3";
const STATIC_ASSETS = [
  "/static/css/styles.css",
  "/static/css/cinematic.css",
  "/static/js/app.js",
  "/static/js/motion.js",
  "/static/js/analyzer.js",
  "/static/js/charts.js",
  "/static/js/analytics_charts.js",
  "/static/js/compare_chart.js",
  "/static/js/assistant.js",
  "/static/js/wellness.js",
  "/static/js/share.js",
  "/static/images/icons.svg",
  "/static/images/hero-visual.svg",
  "/static/images/icon-192.png",
  "/static/images/icon-512.png",
  "/manifest.json"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Only intercept public static UI assets & manifest; let HTML/APIs/uploads bypass SW directly
  if (!url.pathname.startsWith("/static/") && url.pathname !== "/manifest.json") {
    return;
  }

  event.respondWith(
    caches.match(req, { ignoreSearch: true }).then((cached) => {
      if (cached) return cached;
      return fetch(req).then((resp) => {
        if (resp && resp.status === 200 && resp.type === "basic") {
          const copy = resp.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
        }
        return resp;
      });
    })
  );
});
