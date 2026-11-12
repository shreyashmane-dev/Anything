# FUSION-AI Forensic Audit — Phase 8: Safe Cleanup Manifest

**Date:** 2026-11-08  
**Audit Target:** Safe Identification, Manifestation & Controlled Removal of Stale Artifacts  
**Status:** APPROVED FOR EXECUTION  

---

## 1. Cleanup Safety Protocol

In strict adherence to the project rules:
1. The active database `backend/data/database/fusion.sqlite3` is **IMMUTABLE AND PRESERVED**.
2. Environment files (`.env`, `.env.example`) are **PRESERVED**.
3. All feature components, engineering history, and audit reports are **PRESERVED**.
4. No wildcard deletion is performed.
5. All proposed actions are documented with dependency evidence below.

---

## 2. Manifest of Proposed Actions

### Item 1: Stale Legacy Database
- **Relative Path:** `data/fusion.sqlite3`
- **Category:** Category 7 — Duplicate or obsolete implementation
- **File Size:** 147,456 bytes
- **Last Modified:** 2026-11-06 10:45:52 AM
- **Dependency Evidence:** Code search confirms `STORAGE_MANAGER.database_path` strictly resolves to `backend/data/database/fusion.sqlite3`. Nothing connects to `data/fusion.sqlite3`.
- **Action:** Move to `data/archive/fusion_legacy_20261106.sqlite3.bak` or safe deletion with Git preservation.
- **Can Be Regenerated:** Stale data superseded by active database.
- **Risk Classification:** **LOW / SAFE**.

### Item 2: Redundant Precompiled Tailwind Files (Post-PostCSS Migration)
- **Relative Path:** `frontend/app/input.css`
- **Relative Path:** `frontend/app/tailwind.css`
- **Category:** Category 5 — Ad-hoc build artifact / redundant stylesheet
- **Dependency Evidence:** After creating `frontend/postcss.config.js` and including `@tailwind` directives in `frontend/app/globals.css`, these two files are completely replaced by Next.js's native PostCSS pipeline.
- **Action:** Remove once PostCSS is confirmed active.
- **Can Be Regenerated:** Yes, fully regenerated on demand.
- **Risk Classification:** **LOW / SAFE**.

### Item 3: Contaminated Bootstrap Configuration
- **Relative Path:** `backend/.fusion_bootstrap.json`
- **Category:** Category 6 — Temporary test pollution
- **Current Content:** Points to nonexistent temporary folder `D:\TMP\fusion_storage_test_dst_5kb2him9\Migrated_Fusion_Store`.
- **Action:** Reset to canonical storage root:
  ```json
  {
    "storage_root": "D:\\Freelancing\\Fusion\\backend\\data",
    "version": 1,
    "updated_at": "2026-11-08T11:00:00"
  }
  ```
- **Risk Classification:** **LOW / SAFE**.

### Item 4: Obsolete Fallback Route in Device Apps
- **Relative Path:** `backend/api/device_apps.py` (Route `/api/device/apps&limit={raw_limit}`)
- **Category:** Category 7 — Obsolete defensive workaround
- **Dependency Evidence:** Search confirmed zero occurrences of `apps&limit` in the frontend codebase. `fusionApi.ts` properly uses `URLSearchParams`.
- **Action:** Remove the dead fallback route.
- **Risk Classification:** **LOW / SAFE**.

### Item 5: Service Worker Cache Lock Remediation
- **Relative Path:** `frontend/public/sw.js` and `frontend/components/ServiceWorkerRegister.tsx`
- **Category:** Category 1 & 7 — Architectural defect remediation
- **Action:** 
  1. Add automatic unregister and cache eviction when on `localhost` or development mode.
  2. In `sw.js`, change document navigation requests (`request.mode === 'navigate'`) to **Network-First with zero caching**, ensuring browser reloads always fetch the live HTML.
- **Risk Classification:** **CRITICAL REMEDIATION / SAFE**.

