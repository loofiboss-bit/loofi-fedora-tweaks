# Architecture — v39.2.0 "Harmony"

Loofi Fedora Tweaks is structured as a layered, modular desktop application with clean boundaries between UI presentation, domain logic, system service probing, and execution authority.

The canonical architecture contract is maintained in [ARCHITECTURE.md](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/ARCHITECTURE.md); the active roadmap and release publication documents record current scope and evidence.

---

## 1. Runtime Layering

```text
                     main.py
                        │
         ┌──────────────┴──────────────┐
         ▼                             ▼
    GUI (ui/)                      CLI (cli/)
   (PyQt6 views)              (Argparse commands)
         │                             │
         └──────────────┬──────────────┘
                        ▼
                  core/ (Domain)
     ├── PlatformProfile (Detection authority)
     ├── ProductCatalog (Navigation & capability contracts)
     ├── ActionCenterOrchestrator (Planning & mutation authority)
     └── Storage / State (Atomic persistence & Journal)
                        │
                        ▼
                services/ (Probes)
     ├── DNF5 / rpm-ostree / bootc adapters
     ├── Flatpak / fwupd inspection
     ├── Systemd / Journal / Health checks
     └── Hardware / Battery / ZRAM monitors
```

---

## 2. Layer Boundaries & Responsibilities

- **`ui/` (Presentation)**:
  Owns PyQt6 widgets, accessibility hints, theme styling, and responsive layout. UI code **never** directly invokes shell commands, package managers, or mutating file operations.
- **`cli/` (Command-Line Interface)**:
  Parses bounded CLI arguments and emits formatted human text or structured command-specific `--json` payloads. Completely decoupled from Qt; imports zero UI code.
- **`core/` (Domain Logic & Contracts)**:
  Owns business logic, `PlatformProfile` detection, the task catalog, internal operation planning, mutation lease locking, and independent verification.
- **`services/` (Probing & Adapters)**:
  Performs bounded, read-only system inspection across systemd, DNF5, ostree, Flatpak, and hardware sysfs nodes. Free of Qt dependencies.
- **`utils/` (Low-Level Primitives)**:
  File I/O helpers, safe subprocess execution wrappers, and JSON serialization.

---

## 3. PlatformProfile: The Detection Authority

`PlatformProfile` is the shared, immutable authority across both GUI and CLI. It queries and caches:
- Fedora version (`43`, `44`, `45`, `46-preview`, or `unknown` via `FedoraReleasePolicy.fedora45_qualified()`, with Fedora 44 and 45 supported by default in `v37.1.0`).
- Deployment backend (`dnf5`, `rpm_ostree`, `bootc`, or `unknown`).
- Desktop environment (`GNOME`, `KDE`, `XFCE`, `Sway`, `generic`).
- Display server (`wayland` or `x11`).

If an unrecognized backend or distribution is detected, `PlatformProfile` **fails closed**, disabling incompatible mutation workflows rather than assuming traditional Fedora defaults.

---

## 4. Single Mutation Authority

All persistent system modifications must be constructed as typed plans within the internal `core.actions` orchestrator.
- UI buttons and CLI commands only stage plans.
- Mutation leases prevent concurrent write operations.
- Execution requires explicit user authorization via Polkit (`pkexec`).
- Verification is performed post-execution using an independent probe.
