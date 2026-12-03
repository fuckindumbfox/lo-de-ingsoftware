{% load static %}const PRECACHE_PREFIX = "gimnasio-precache-";
const PRECACHE_NAME = `${PRECACHE_PREFIX}v1`;
const OFFLINE_URL = "{% url 'offline' %}";
const PRECACHE_URLS = [
  OFFLINE_URL,
  "{% static 'css/bootstrap.min.css' %}",
  "{% static 'css/main.css' %}",
  "{% static 'js/bootstrap.bundle.min.js' %}",
  "{% static 'js/htmx.min.js' %}",
  "{% static 'manifest.json' %}",
  "{% static 'icons/icon-192.png' %}",
  "{% static 'icons/icon-512.png' %}",
];

importScripts("{% static 'js/workbox-sw.js' %}");

workbox.setConfig({
  debug: false,
  modulePathPrefix: "/static/js/workbox/",
});

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(PRECACHE_NAME)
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
            .filter(
              (key) =>
                key.startsWith(PRECACHE_PREFIX) && key !== PRECACHE_NAME
            )
            .map((key) => caches.delete(key))
        )
      )
      .then(() => self.clients.claim())
  );
});

// POST requests and HTMX fragments always go to the network so form
// submissions and partial updates are never served from a stale cache.
workbox.routing.registerRoute(
  ({ request }) => request.method === "POST",
  new workbox.strategies.NetworkOnly(),
  "POST"
);

workbox.routing.registerRoute(
  ({ request }) => request.headers.get("HX-Request") === "true",
  new workbox.strategies.NetworkOnly()
);

workbox.routing.registerRoute(
  ({ request }) => request.mode === "navigate",
  new workbox.strategies.NetworkFirst({
    cacheName: "gimnasio-pages-v1",
    networkTimeoutSeconds: 3,
    plugins: [
      new workbox.expiration.ExpirationPlugin({
        maxEntries: 30,
        maxAgeSeconds: 7 * 24 * 60 * 60,
      }),
    ],
  })
);

workbox.routing.registerRoute(
  ({ url }) => url.pathname.startsWith("/static/"),
  new workbox.strategies.CacheFirst({
    cacheName: "gimnasio-static-v1",
    plugins: [
      new workbox.expiration.ExpirationPlugin({
        maxEntries: 60,
        maxAgeSeconds: 30 * 24 * 60 * 60,
      }),
    ],
  })
);

workbox.routing.setCatchHandler(({ event }) => {
  if (event.request.mode === "navigate") {
    return caches.match(OFFLINE_URL);
  }
  return Response.error();
});
