// FUSION-AI Resilient Service Worker
// Provides high-availability caching for static assets with safe passthrough for APIs & documents

const CACHE_NAME = "fusion-static-v3";

// Install: Skip waiting immediately
self.addEventListener("install", (event) => {
  self.skipWaiting();
});

// Activate: Claim clients and purge ALL stale caches
self.addEventListener("activate", (event) => {
  event.waitUntil(
    Promise.all([
      caches.keys().then((keys) => {
        return Promise.all(
          keys.map((key) => {
            console.log("[SW] Purging cache:", key);
            return caches.delete(key);
          })
        );
      }),
      self.clients.claim(),
    ])
  );
});

// Fetch: Never intercept navigation or APIs
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);

  // 1. Never intercept non-HTTP(S)
  if (!url.protocol.startsWith("http")) return;

  // 2. Document navigations: NEVER cache HTML documents (always fetch fresh from server)
  if (event.request.mode === "navigate" || url.pathname === "/") {
    return; // Pass through to network natively
  }

  // 3. API, Health, and WebSocket endpoints: Network-Only with Safe Synthetic Catch
  const isApi =
    url.pathname.startsWith("/api/") ||
    url.pathname.startsWith("/health") ||
    url.pathname.startsWith("/ws") ||
    url.port === "8000";

  if (isApi) {
    event.respondWith(
      fetch(event.request).catch((err) => {
        return new Response(
          JSON.stringify({
            status: "error",
            error: "Backend offline or unreachable",
            endpoint: url.pathname,
            offline: true,
            timestamp: Date.now(),
          }),
          {
            status: 503,
            statusText: "Service Unavailable",
            headers: {
              "Content-Type": "application/json",
              "X-Fusion-Offline": "true",
            },
          }
        );
      })
    );
    return;
  }

  // 4. Static chunks & media assets only
  event.respondWith(
    caches.match(event.request).then((cachedResponse) => {
      const fetchPromise = fetch(event.request)
        .then((networkResponse) => {
          if (networkResponse && networkResponse.status === 200 && networkResponse.type === "basic") {
            const responseToCache = networkResponse.clone();
            caches.open(CACHE_NAME).then((cache) => {
              cache.put(event.request, responseToCache);
            });
          }
          return networkResponse;
        })
        .catch(() => cachedResponse || new Response("Asset offline", { status: 404 }));

      return cachedResponse || fetchPromise;
    })
  );
});
