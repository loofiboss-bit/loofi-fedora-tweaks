# GUI Reference — v39.2.0 "Harmony"

Loofi Fedora Tweaks opens on **Overview**, unless reopening the last page is
enabled. Seven primary Everyday destinations are always available. Selecting a
destination or search result navigates without applying a change.

```text
Header: [Search Ctrl+K]
Sidebar:
├── Overview   (default start page)
├── Tweaks
├── Apps
├── Updates
├── Health
├── Blueprint
├── Activity
├── Tools      (collapsed group)
│   ├── System
│   ├── Storage
│   ├── Network
│   ├── Security
│   └── Logs
└── Settings   (footer)
```

Expand **Tools** to inspect advanced pages. Existing advanced-tools preferences
are retained. Settings stays at the bottom of the sidebar.

## Overview

A task-oriented dashboard presents explainable local **System Insights** (with
severity, rationale, evidence, freshness, and expected benefit), recent
maintenance status, optional everyday guides, and a collapsible live hardware
monitor (CPU, memory, GPU, storage, network/disk activity, temperatures, and
battery). Each reading identifies its source, time, and state. **Collecting**,
**Unavailable**, **Read failed**, and **Last known value** distinguish pending,
unsupported, failed, and old evidence. Missing readings are not zero values.

Measurements refresh every two seconds, sensors every five seconds, with up to
60 samples per graph. **Pause** retains the last values and **Resume** establishes
a fresh baseline. Collection pauses when neither Overview nor System Monitor
is visible or the window is hidden/minimized. Sleeping GPUs are not queried
automatically; the dashboard installs no tools or drivers.

## Tweaks

Use **Settings** for individual controls and **Profiles** for editable profile copies and comparisons. Drafts survive switching between these views. A successful save opens review for that exact copy. Each setting exposes user/computer scope, current-vs-target comparison, and requested/verified values.

Tweaks lists **84** controls across GNOME (46), KDE Plasma (36), and shared
system settings (2), grouped by theme (Appearance, Desktop, Files, Interaction,
Privacy, Input, Windows, Sound, Power, System & Packaging). The full list with Loofi standard values is generated in
[docs/TWEAKS.md](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/TWEAKS.md).

- Each row shows the current value read from the system. Changes are checked
  before and after they run.
- **Use Loofi standard value** applies the catalog's curated reference value;
  it does not necessarily match the installed desktop's own default.
- **Restore previous value** is offered when verified history can safely
  recover the immediately preceding value.
- **Changed** filters settings that differ from Loofi's curated reference value.
- A fresh check blocks restoration when the setting has drifted since the
  verified change.
- Search matches titles and descriptions.

![Tweaks](images/tweaks.png)

## Apps

Use **Catalog**, **Installed**, and **Sources** to discover applications, inspect installed identities, and review package-source context. Selected applications remain editable independently of filters.

A curated, searchable catalog with availability, source, and installation scope.
Selected apps remain in the fixed review summary while the catalog scrolls or
filters change. Flatpak is
preferred for GUI applications; RPM is used for trusted CLI and system tools.

![Apps](images/apps.png)

## Updates

System, Flatpak and Firmware are separate cards with one primary action each:
**Check**, **Update**, **Continue** or **Verify**.

![Updates](images/updates.png)

## Health

Health starts from 16 real user symptoms (including graphics/KDE Plasma and
post-change regressions), runs read-only diagnostics with explicit non-causal
subsystem correlation, links to **System Check & Trends** in one click, and
offers one supported operation or instruction. There is no **Fix all**.

![Health](images/health.png)

## Blueprint

**Blueprint** (**My Fedora configuration**) is a primary Everyday destination
for saving, versioning, comparing, and restoring personal Fedora setups
(`loofi.setup/v1` and opt-in `loofi.setup/v2`). Set an active drift reference,
diff two saved configurations side by side, inspect external-change attribution
and RPM-vs-Flatpak conflicts, and review selective restorations through Action
Center.

## Activity

Operation status retains its origin, individual outcome, and return navigation. Result links target Activity only when the operation has a real run ID.

Inspect **Needs you**, **In progress**, or **History**, then select a change for
its recorded before/after evidence, verification, and available recovery.
**Restore previous value** recovers eligible recorded evidence; **Use Loofi
standard value** applies the curated reference. Both use reviewed, verified
operations.

## Settings and accessibility

Settings is opened from the sidebar footer. Choose the interface language
(**English**, **Svenska**, or **System default** via Qt `QTranslator` and
compiled `sv.qm`), and configure theme (**Follow system theme**, dark, light,
and high-contrast). Search uses `Ctrl+K` and never executes from the result
list.

![Settings](images/settings.png)
