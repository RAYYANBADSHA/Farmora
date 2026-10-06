/*
 * Farmora service worker — makes the site installable and fast on repeat
 * visits over slow mobile connections.
 *
 * - Built JS/CSS (/assets/*, content-hashed so they never change) and
 *   icons/fonts: cache-first.
 * - Page navigations: network-first, falling back to the cached app shell
 *   when offline, so the app still opens.
 * - API calls, media and anything cross-origin except fonts: never touched.
 *   Listings, bids and messages must always be live.
 */

const VERSION = "farmora-v1";
const SHELL = ["/", "/manifest.webmanifest", "/icons/icon-192.png", "/favicon.svg"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(VERSION).then((cache) => cache.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

function isStaticAsset(url) {
  return (
    (url.origin === self.location.origin &&
      (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/icons/"))) ||
    url.hostname === "fonts.gstatic.com" ||
    url.hostname === "fonts.googleapis.com"
  );
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);

  if (request.mode === "navigate" && url.origin === self.location.origin) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          const copy = response.clone();
          caches.open(VERSION).then((cache) => cache.put("/", copy));
          return response;
        })
        .catch(() => caches.match("/"))
    );
    return;
  }

  if (isStaticAsset(url)) {
    event.respondWith(
      caches.match(request).then(
        (cached) =>
          cached ||
          fetch(request).then((response) => {
            if (response.ok) {
              const copy = response.clone();
              caches.open(VERSION).then((cache) => cache.put(request, copy));
            }
            return response;
          })
      )
    );
  }
});
