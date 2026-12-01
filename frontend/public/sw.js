// Service Worker for Huawei Cloud Wi-Fi & Starlink Controller (PWA)
const CACHE_NAME = "wifi-control-v10";

self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      );
    })
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  // Only handle GET requests with http / https scheme (ignore chrome-extension://, WebSocket, etc.)
  if (event.request.method !== "GET") return;
  if (!event.request.url.startsWith("http://") && !event.request.url.startsWith("https://")) return;

  // Pass WebSocket, API, and Auth requests directly to network
  if (
    event.request.url.includes("/api/") ||
    event.request.url.includes("/ws/") ||
    event.request.url.includes("/auth/") ||
    event.request.url.includes("/oauth/")
  ) {
    return;
  }

  // Network-First for HTML documents to always deliver the newest React build
  if (event.request.mode === "navigate" || event.request.destination === "document") {
    event.respondWith(
      fetch(event.request)
        .then((response) => {
          if (response && response.status === 200) {
            const clone = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone)).catch(() => {});
          }
          return response;
        })
        .catch(() => caches.match(event.request))
    );
    return;
  }

  // Network-First for JS and CSS assets to prevent running outdated bundles
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        if (response && response.status === 200) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone)).catch(() => {});
        }
        return response;
      })
      .catch(() => caches.match(event.request))
  );
});

self.addEventListener("push", (event) => {
  let data = { title: "Wi-Fi Controller", body: "Ada pemberitahuan baru." };
  try { data = Object.assign(data, event.data ? event.data.json() : {}); } catch (e) { /* plain text */ }
  event.waitUntil(self.registration.showNotification(data.title, {
    body: data.body,
    tag: "wifi-controller-alert",
    renotify: true
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(self.clients.matchAll({ type: "window" }).then((list) => {
    for (const c of list) { if ("focus" in c) return c.focus(); }
    return self.clients.openWindow("/");
  }));
});
