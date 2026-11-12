# FUSION-AI — Master UI Design Specification

## 1. Design Philosophy & References

FUSION-AI combines the best visual and interaction patterns of:
- **Linear**: High information density without clutter, precise typography, 1px subtle borders (`rgba(255, 255, 255, 0.08)`), dark matte surfaces, consistent status badges, and keyboard-first ergonomics.
- **Raycast**: Clean split-pane details, searchable lists, action triggers, refined keycap badges, and immediate feedback.
- **Voxa & Samantha UI**: Clean audio-reactive voice visualization, fluid organic energy deformation, and clear conversational state communication.

## 2. Colour System & Design Tokens

### Cockpit & Surfaces
- **Canvas Base**: `#030508` (Deep Space Black)
- **Primary Surface**: `#07111F` (Midnight Navy)
- **Secondary Surface**: `#0B182B` (Elevated Surface)
- **Card / Popover Surface**: `rgba(11, 24, 43, 0.88)` with `backdrop-filter: blur(24px)`
- **Border Default**: `rgba(101, 191, 255, 0.12)`
- **Border Active / Focus**: `rgba(245, 166, 35, 0.65)` (Amber Focus)
- **Cockpit Accent**: `#F5A623` (Restrained Warm Amber)
- **Cockpit Accent Gradient**: `linear-gradient(135deg, #F5A623 0%, #FF8C42 100%)`

### Typography
- **Primary Text**: `#F4F7FC` (Crisp readable high contrast)
- **Secondary Text**: `#929EAE` (Muted metadata and labels)
- **Tertiary Text**: `#586577` (Subtle placeholders and captions)
- **Font Stack**: `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Inter", sans-serif`
- **Monospace Stack**: `"JetBrains Mono", "SF Mono", "Fira Code", monospace`

### AI Voice Core Palette
- **Electric Blue**: `#1677FF`
- **Cyan**: `#00D9FF`
- **Turquoise**: `#20E6D0`
- **Emerald Accent**: `#00F5A0`
- **Core Void**: `#020408`

## 3. Core Visual Identity Specification

The AI Core is an organic, fluid, circular energy entity:
- **Inner Void**: Deep dark void representing computational depth.
- **Energy Boundary**: Continuously deforming perimeter driven by 3D Simplex noise and multi-frequency FFT audio spectrum. Never a uniform static circle or spinning wireframe.
- **Internal Caustics**: Flowing volumetric illumination with subtle chromatic refraction and specular glints.
- **Center Waveform**: Harmonic multi-layered sine waveform reacting to assistant speech and user microphone.
- **State Semantics**:
  - `idle`: Gentle organic breathing at 0.8 Hz, subtle perimeter ripples, subdued luminescence.
  - `connecting`: Concentric scanning pulses with controlled phase shifts.
  - `listening`: High-responsiveness boundary deformation coupled to live mic input amplitude and frequency spectrum.
  - `thinking`: Swirling internal caustic vortices with electric blue illumination.
  - `speaking`: Dynamic multi-harmonic perimeter waves driven by TTS audio playback.
  - `error`: Restrained ruby-amber pulse without aggressive visual flashing.
  - `disabled`: Static low-opacity translucent silhouette with dormant waves.

## 4. Distinct Information Architectures for All 18 Features

| Category | Subsystem | UI Architecture Type | Key Layout Components |
|---|---|---|---|
| **Operator & Personal** | 1. Operator Profile | Account & Identity Management | Identity card, verified session token, connected devices, credential security, audit timestamp |
| | 2. AI Assistant & Chat | Modern AI Conversation Workspace | Split conversation history sidebar, message stream, code highlighter, markdown, audio playback, token metrics |
| | 3. Long-Term Memory | Structured Knowledge Management | Category filter tabs, search bar, structured fact table, detail view drawer, edit/delete controls |
| | 4. Conversation History | Searchable History & Retrieval Archive | Date-grouped timeline, preview cards, execution status, keyword search, conversation restore & purge |
| **Intelligence & Agents** | 5. Specialist Workforce | Multi-Agent Management Console | Specialist grid/list, capability badges, real execution telemetry, task assignment drawer, dispatch logs |
| | 6. Deep Research Agent | Comprehensive Research Workspace | Topic input, multi-step progress stepper, structured findings, citation links, summary export |
| | 7. File Intelligence | Dual-Pane File Manager | Breadcrumb folder navigation, file details, text previewer, safe delete with confirmation, storage quota |
| | 8. Voice & Speech Lab | Audio Studio Workspace | Live mic FFT spectrum, STT/TTS engine selection, language test switcher, voice sample playback |
| **Productivity & Automation** | 9. Task Management | Kanban & Priority List Workspace | Filterable task table, priority badges, deadline pickers, completion toggle, real backend persistence |
| | 10. Productivity & Reminders | Daily Briefing & Agenda Workspace | Daily summary widget, upcoming reminders list, quick note composer, calendar schedule |
| | 11. Automations & Workflows | Workflow Pipeline Manager | Step-based visual graph, Watch-Me recording trigger, workflow replayer, execution log drawer |
| | 12. System Notifications | Enterprise Notification Center | Category filters (Security, Agent, System), read/unread toggles, timestamp sorting, bulk actions |
| **Devices & Companions** | 13. Windows Desktop Control | System Diagnostics & App Launcher | Live CPU/Memory/Disk telemetry meters, safe application launcher, process manager, confirmation guards |
| | 14. Autonomous Intelligence | Agent Process Orchestration Monitor | Active agent task dependency DAG, execution stage pipeline, intervention controls, approval gates |
| | 15. Android Device Link | Mobile Companion Hub | ADB connection state, battery & wifi meters, QR pairing modal, remote launch triggers |
| **System & Security** | 16. Security Center & Audit | Security Administration Console | Emergency stop interlock, SHA-256 audit log verifier, allowlist manager, permission toggles |
| | 17. Application Settings | Polished Settings Workspace | Tabbed categories (Appearance, Voice, Storage, Behavior), storage root browser, backup/restore manager |
| | 18. About FUSION-AI | System Architecture & Provenance | Architecture overview, versioning, verified local runtime capabilities, license registry |

