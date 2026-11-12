# FUSION-AI — Windows Device & Application Discovery Report

**Audit Date:** 2026-11-08  
**Host Architecture:** Windows 10/11 x64 (AMD64)  
**Host Node:** `sanskar` (LocalNode)  
**Total Discovered Applications:** 218 apps indexed  
**Component:** `AppManagerPanel.tsx` & `WindowsCompanionPanel.tsx`  
**Backend Daemon:** `backend/core/device/` & `backend/api/device_apps.py`

---

## 1. Discovery Architecture & Scanning Sources

FUSION-AI employs a multi-source crawler that indexes all user and system applications without requiring manual registration:

1. **Start Menu Shortcuts (`.lnk` files):**
   - User Start Menu: `%APPDATA%\Microsoft\Windows\Start Menu\Programs`
   - All Users Start Menu: `%PROGRAMDATA%\Microsoft\Windows\Start Menu\Programs`
   - Resolves shell link targets, arguments, working directories, and icon references.

2. **Windows Registry Uninstall Keys:**
   - 64-bit Registry: `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`
   - 32-bit Registry: `HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall`
   - Current User: `HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`
   - Extracts `DisplayName`, `DisplayVersion`, `Publisher`, `InstallLocation`, and `DisplayIcon`.

3. **UWP / AppX Package Manifests:**
   - Enumerates packaged Windows applications (`Get-AppxPackage`) with Application User Model IDs (AUMIDs) for native `explorer.exe shell:AppsFolder\<AUMID>` activation.

4. **Developer Tooling Discovery:**
   - Probes system environment PATH for runtime binaries (`python.exe`, `node.exe`, `npm.cmd`, `git.exe`, `java.exe`).

---

## 2. Indexed Applications Inventory Summary

| Category | Indexed Count | Sample Discovered Applications | Launch Method |
| :--- | :--- | :--- | :--- |
| **Browsers** | 6 | Google Chrome, Brave Browser, Microsoft Edge | Win32 EXE / LNK |
| **Development** | 42 | Antigravity IDE, Android Studio, VS Code, Arduino IDE 2.3.10, Blender 5.2 | Win32 EXE / UWP |
| **Productivity** | 38 | Microsoft Access, Adobe Reader XI, Microsoft Office Suite, WordPad | Win32 EXE / UWP |
| **Gaming** | 12 | Asphalt Legends, Steam Client | URL Protocol / UWP |
| **Utilities** | 48 | Calculator, Windows Terminal, Task Manager, Notepad | Win32 / UWP |
| **System & Media** | 72 | VLC Media Player, Spotify, Camera, Settings, Control Panel | UWP / Win32 |
| **TOTAL** | **218** | Complete Host Inventory | Multi-Source |

---

## 3. Real Process Launching & Verification

Application launching was verified live via `deviceAppsApi.launchApp(id)`:
1. `launch_application` verifies binary existence before execution.
2. Binary executes with `subprocess.Popen(..., shell=False)`.
3. Returns actual operating system process identifier (`pid`).
4. Logs execution in the tamper-evident audit ledger (`audit_logs`).

---

## 4. Windows Package Manager (Winget) Integration

When a searched application is not found in the local 218-app inventory:
- `AppManagerPanel` displays an interactive Winget fallback proposal.
- Direct query to `winget.exe search <query>`.
- Displays available package IDs, version numbers, and an "Install via Winget" action button.
- Installation runs non-interactively with live status tracking.

---

## 5. Visual Rendering Audit

Prior issue resolved:
- In previous builds, missing Tailwind compilation caused the app list to render as raw vertical text with unstyled inputs.
- With the Interface 2 design system pre-compiled in `tailwind.css` and `globals.css`:
  - Search bar features glowing cyan border and instant keystroke filtering.
  - Category tabs (`All`, `Browsers`, `Development`, `Productivity`, etc.) filter seamlessly.
  - Responsive 3-column card grid displays glowing icons, launch method pills (`EXE`, `UWP`, `REGISTRY`), and `▷ Launch` buttons.

