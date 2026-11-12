"use client";

import { useEffect } from "react";

export default function ServiceWorkerRegister() {
  useEffect(() => {
    if (typeof window === "undefined" || !("serviceWorker" in navigator)) {
      return;
    }

    const isLocalhost =
      window.location.hostname === "localhost" ||
      window.location.hostname === "127.0.0.1" ||
      window.location.hostname.endsWith(".local");

    // In local development, proactively unregister service workers and purge stale caches
    // to guarantee live source code and hot module updates are never intercepted.
    if (isLocalhost) {
      navigator.serviceWorker.getRegistrations().then((registrations) => {
        for (const registration of registrations) {
          registration.unregister().then((success) => {
            if (success) {
              console.log("[SW] Localhost: Unregistered active service worker for live development.");
            }
          });
        }
      });

      if ("caches" in window) {
        caches.keys().then((keys) => {
          for (const key of keys) {
            caches.delete(key).then(() => {
              console.log(`[SW] Localhost: Purged stale cache: ${key}`);
            });
          }
        });
      }
      return;
    }

    // Production (Non-localhost) registration
    navigator.serviceWorker
      .register("/sw.js")
      .then((reg) => {
        if (reg.waiting) {
          reg.waiting.postMessage({ type: "SKIP_WAITING" });
        }
        reg.onupdatefound = () => {
          const installing = reg.installing;
          if (installing) {
            installing.onstatechange = () => {
              if (installing.state === "installed" && navigator.serviceWorker.controller) {
                console.log("[SW] New content available; will apply on reload.");
              }
            };
          }
        };
      })
      .catch((err) => {
        console.warn("[SW] Registration skipped or failed:", err);
      });
  }, []);

  return null;
}
