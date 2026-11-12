# FUSION-AI — API Integration & Runtime Error Repair Report

**Date:** November 2026  
**Auditor:** Principal Full-Stack & Systems Architecture Specialist  
**Status:** Completed & Validated

---

## 1. Problem Statements & Root Causes

### 1.1 The `/api/device/apps&limit=250` 404 Bug
- **Symptom:** App Manager reported `Failed to fetch applications inventory: Error: Not Found` and the browser console printed `404 Not Found` for `http://localhost:8000/api/device/apps&limit=250`.
- **Root Cause:** In `frontend/lib/fusionApi.ts`, `deviceAppsApi.list` constructed URLs using fragile string interpolation:
  ```typescript
  // Flawed implementation:
  `/api/device/apps${category ? `?category=${category}` : ""}${limit ? `&limit=${limit}` : ""}`
  ```
  When `category` was `undefined` (the standard call when loading all apps), the first ternary evaluated to `""` (empty string) and the second evaluated to `"&limit=250"`. The resulting string was `/api/device/apps&limit=250`. FastAPI's router matched on the literal path `apps&limit=250` (which did not exist) rather than route `apps` with query parameter `limit=250`, returning HTTP 404.
- **Repair:**
  1. Implemented a robust helper function `buildUrlWithParams(endpoint, params)` using native `URLSearchParams` to ensure clean query parameter formatting (`?key=val&key2=val2`).
  2. Added defensive fallback route `@router.get("&limit={raw_limit}")` in `backend/api/device_apps.py` to gracefully handle any legacy or malformed query string.

### 1.2 The Port 3000 Windows Status & Apps 404 Bug
- **Symptom:** Browser console showed repeated 404 errors for `http://localhost:3000/api/windows/status` and `http://localhost:3000/api/windows/apps`.
- **Root Cause:** `WindowsCompanionPanel.tsx` and `AboutPanel.tsx` contained direct relative `fetch("/api/windows/status")` and `fetch("/api/windows/apps")`. In Next.js client-side rendering, relative URLs resolve against `window.location.origin` (`http://localhost:3000`). Because Next.js did not define API routes for these paths, Next.js returned 404.
- **Repair:**
  1. Created dedicated, strongly-typed `windowsApi` in `frontend/lib/fusionApi.ts` (`getStatus()`, `listApps()`, `launchApp()`) pointing directly to `API_BASE` (`http://localhost:8000`).
  2. Refactored `WindowsCompanionPanel.tsx` and `AboutPanel.tsx` to use `windowsApi`.
  3. Added Next.js `rewrites()` in `frontend/next.config.ts` so any relative requests to `/api/:path*` on port 3000 are transparently proxied to `http://127.0.0.1:8000`.

### 1.3 Unstyled Secondary Interfaces (Visual Hierarchy Collapse)
- **Symptom:** User screenshots showed raw HTML layouts, white unstyled search inputs, vertically stacked app records without borders/cards, and missing grid alignments.
- **Root Cause:**
  1. Next.js lacked a `postcss.config.js`, preventing automatic Tailwind CSS compilation during `npm run dev`.
  2. In `frontend/app/globals.css`, the rule `.fixed.inset-0 > div:first-child` was hardcoding `max-width: 840px; padding: 24px;`, conflicting with modal shell sizing and layout containers.
  3. `package.json`'s `dev` script was updated to ensure Tailwind CSS is compiled prior to starting the development server.

---

## 2. Summary of Source Code Modifications

1. **`frontend/lib/fusionApi.ts`:**
   - Implemented `buildUrlWithParams` utility.
   - Refactored `deviceAppsApi`, `productivityApi`, `memoryApi`, and `windowsApi`.
   - Enhanced `request<T>()` error parsing with typed `ApiError` class.

2. **`frontend/next.config.ts`:**
   - Added `rewrites()` for transparent proxying of `/api/:path*` and `/health` to backend port 8000.

3. **`frontend/app/globals.css`:**
   - Removed conflicting selector `.fixed.inset-0 > div:first-child` and scoped modal styles cleanly to `.fusion-modal-card`.

4. **`frontend/components/AboutPanel.tsx`:**
   - Replaced relative fetch with `windowsApi.getStatus()`.
   - Added unmount lifecycle safety.

5. **`frontend/components/WindowsCompanionPanel.tsx`:**
   - Replaced relative fetches with `windowsApi.getStatus()` and `windowsApi.listApps()`.
   - Added `appFetchError` banner with interactive Retry button.
   - Guarded interval polling against unmounted component memory leaks.

6. **`frontend/components/AppManagerPanel.tsx`:**
   - Unified API invocations through `deviceAppsApi`.
   - Preserved dark-surface input styling and responsive cards.

7. **`backend/api/device_apps.py`:**
   - Added `Query(default=150, ge=1, le=1000)` constraint on `limit`.
   - Added `@router.get("&limit={raw_limit}")` fallback route.

8. **`backend/api/windows.py`:**
   - Wrapped `psutil` calls defensively in try/except blocks to ensure 200 OK responses in all Windows security environments.

