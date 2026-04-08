const CACHE_NAME = "emudeck-rgsx-local-v1";
const APP_SHELL = [
  "/",
  "/static/app.css",
  "/static/app.js",
  "/static/icon.svg",
  "/manifest.webmanifest",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)));
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;
  if (!(url.pathname === "/" || url.pathname.startsWith("/static/") || url.pathname === "/manifest.webmanifest")) return;
  event.respondWith(caches.match(event.request).then((cached) => cached || fetch(event.request)));
});
