# Roadmap

## v39.2.0 Harmony — polish, UI/UX, scaling and stability (2026-12-29)

Focused quality and usability update on top of `v39.1.0 Harmony` for Fedora 45 and KDE Plasma 6.
See [v39.2.0 release notes](docs/releases/RELEASE-NOTES-v39.2.0.md).

1. **Unified borders, controls and 100–200% scaling:** Fix header `Guide:` menu-button overlap, deduplicate `base.qss`, unify surface vs interactive control borders, style combobox popups and checkbox/radio states, and replace rigid `setFixedSize` dialog/toast geometry with font-metric-aware sizing.
2. **Human-readable everyday copy & cleaner hierarchy:** Replace raw internal status tokens and action slugs in Overview and Insights, add hairline dividers to Next steps and Maintenance, align page margins across routes, make Everyday guides compact, and scale Health symptom cards to 3 columns on wide windows.
3. **Regression guards & Swedish i18n:** Catch `QToolButton::menu-button` overlaps automatically in `capture_control_center_screenshots.py`, remove legacy `.qss.bak` files and `utils.audit` test deprecation warnings, and synchronize compiled Swedish (`sv.qm`) translations.

## v39.1.0 Harmony — released 2026-12-18

Fedora 45 and Plasma 6 are the primary target. English is the primary language.
The [release notes](docs/releases/RELEASE-NOTES-v39.1.0.md) record verification and limitations.

1. Keep Overview compact with shared measurements and explanations on demand.
2. Connect natural search to settings, profiles and evidence. Keep personal changes direct and independently verified.
3. Preserve the Blueprint reference while adapting a local variant and recording chronological revisions.
4. Distinguish partial update results and scoped installations. Follow recorded actions to their outcomes.
5. Use the [risk-based release checklist](docs/RELEASE_CHECKLIST.md). Earlier VM requirements describe their respective releases only.

## v38.1.0 Nexus

The [release notes](docs/releases/RELEASE-NOTES-v38.1.0.md) track release requirements.
The candidate RPM passed the required Fedora 45 KDE Wayland reboot checks on 2026-12-16.

1. **Architecture, stability and baseline measurements** — share local observations between Overview and the CLI, preserve missing evidence and measure startup and navigation against a named revision.
2. **Action plans and smart resume** — save selected personal settings before execution, verify each result and request new approval after interruption.
3. **Shared interface and Smart Start** — offer supported goals, a common settings review and optional technical explanations.
4. **Blueprint Intelligence** — compare the active reference, distinguish application scopes and review changed settings selectively.
5. **Smart Maintenance** — route observations to the relevant update, installation, trend or Activity record and keep uncertain results visible.
6. **Performance, accessibility and languages** — isolate reference inspection from live measurement refreshes, keep disclosure state and check keyboard interaction and translated labels.
7. **Regression testing, Fedora 45 VM and release evidence** — require guest tests on the candidate RPM before and after a real reboot, including interrupted profile review and offline update readback.

## v37.1.0 Nexus — published

Published on 2026-12-11 from `master` commit `fbd5f49` (tag `v37.1.0`, [GitHub Release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v37.1.0), [COPR build 11476727](https://copr.fedorainfracloud.org/coprs/loofitheboss/loofi-fedora-tweaks/build/11476727/)) for **`fedora-44-x86_64`** and **`fedora-45-x86_64`**. See [v37.1.0 release notes](docs/releases/RELEASE-NOTES-v37.1.0.md) and [publication evidence](docs/reports/V37.1.0_RELEASE_PUBLICATION.md).

**v37.1.0 Nexus** transforms Loofi Fedora Tweaks from a collection of standalone system utilities into a cohesive, context-aware Fedora 45 / KDE Plasma 6 control center while preserving the Epoch-1 versioning scheme (`v37.1.0` preserves historical pre-epoch tags `v37.0.0`–`v50.0.0` untouched):

1. **Foundation, Reliability & Architecture Consolidation:** Promoted `FedoraReleasePolicy.fedora45_qualified()` as the runtime default (`44` & `45` supported, `46-preview` preview), fixed `MaintenanceTrendAnalyzer` incomplete-snapshot false resolution, introduced a unified read-only `SystemContextService`, and deleted dead legacy UI/diagnostic modules (`core/home/*`, Atlas v4 wizards, `HealthScoreManager`, `SmartLogViewer`).
2. **Security, Action Center Hardening & Performance:** Enforced AST `direct-pkexec` boundary checks, replaced predictable `/tmp` audit fallbacks with `0700` private temp directories, hardened `ActionPlanStore` retention/pinning and interrupted-run observation, cached `get_platform_profile()` and maintenance reads, guarded suspended NVIDIA dGPUs, parallelized tweak snapshots, and `LC_ALL=C`-hardened system probes.
3. **Local Deterministic System Insights:** Added `InsightsEngine` (`core/insights/`) and `loofi-fedora-tweaks insights [--json]` surfacing prioritized, explainable recommendations with explicit evidence, freshness, benefit, and non-dismissed state without external AI or background daemons.
4. **Blueprint 2.0 (Configuration Intelligence):** Preserved 100% `loofi.setup/v1` compatibility while adding opt-in `loofi.setup/v2`, local library v2 version lineage and active drift references, side-by-side configuration diffs, external-change drift attribution, RPM-vs-Flatpak conflict detection, selective restore planning, and `setup diff|drift|history|export` CLI commands.
5. **Smart Troubleshooting & Fedora 45 / Plasma 6 Platform Updates:** Updated KWin scripting to Plasma 6 APIs, added `plasma-login-manager` and Fedora 45 DNF5 repo path support, fixed `kscreen-doctor --json`, hybrid GPU sysfs detection, NVMe/Btrfs probes, and added subsystem-matched non-causal correlation alongside `graphics_plasma_problem` and `post_change_regression` troubleshooting profiles.
6. **Unified Everyday UI/UX & Localization Foundation:** Promoted **Blueprint** to a primary Everyday sidebar destination (7 items), upgraded `Overview` with explainable insight rows, added 1-click **System Check & Trends** navigation from `Health`, unlocked `I18nManager` + `QTranslator` in `Settings`, and shipped compiled Swedish (`sv.qm`) translations alongside the English source catalog.

### Historical post-v37.1.0 focus

- **Optional live Fedora 45 VM matrix:** Execute `python3 -m e2e.vm test-full --fedora-release 45 --reboot-check` on a host meeting memory/disk requirements to add end-to-end guest artifacts alongside host/CI verification.
- **Native physical desktop / AT-SPI validation:** Verify live KDE Plasma 6 Wayland, GNOME Wayland, and Orca screen-reader sessions on Fedora 45 hardware.

## Strategic Direction (v36.2.0 Blueprint) — KDE Plasma & Fedora 45 Focus

Stages 1–6 of the post-v36.1.0 strategic development plan prioritized **KDE Plasma 6 and Fedora 45** alongside Fedora 44 compatibility and Action Center verification guarantees, and are shipped in **[v36.2.0 Blueprint](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v36.2.0)**:

1. **Stage 1 — Stability, Security, Packaging & Release Sync (Completed in `v36.2.0`):** Removed `.copr/Makefile` `%check` bypass, stabilized `QScrollArea` ownership under active Qt AT-SPI (`owns_scroll = True`), closed legacy confirmation/path bypasses, fixed `TweaksPage.showEvent()` redundant refresh, and aligned release metadata across `SECURITY.md`, `ROADMAP.md`, `loofi-fedora-tweaks.metainfo.xml`, and `wiki/`.
2. **Stage 2 — Cohesive UX & Non-Blocking Interface (Completed in `v36.2.0`):** Moved synchronous `Tools` probes off the Qt main thread, streamlined `Overview` into a task-oriented layout with a collapsible live hardware monitor, consolidated duplicate Flatpak update prompts, surfaced inline `Activity` recovery banners, and standardized on `ReviewedActionDialog`.
3. **Stage 3 — Core Feature Integration (Completed in `v36.2.0`):** Added side-by-side comparison summaries and quick review actions for **My Fedora configuration (Blueprint)**, current-vs-target comparison and searchable profiles in `Tweaks`, and improved `HealthScoreManager`, `HardwareProfiles`, and `AnsibleExporter` heuristics.
4. **Stage 4 — Architectural Simplification ("Delete over hide") (Completed in `v36.2.0`):** Retired orphaned compatibility shims (`core/profiles/*`, `ui/logs_tab.py`, `ui/performance_tab.py`, `cli/action_plans.py`, `core/diagnostics/gaming_audit.py`), decomposed oversized hardware and shell modules below architectural line budgets, and cached static OS/CPU reads.
5. **Stage 5 — Selective KDE Plasma 6 & Fedora 45 Enhancements (Completed in `v36.2.0`):** Added `FedoraReleasePolicy.fedora45_qualified()` (`supported_stable_releases=("44", "45")`) and `TARGETS["45"]`, added KDE Plasma 6 tweaks (`kde-touchpad-natural-scroll` and `kde-dolphin-browse-archives`, bringing the catalog to **84** controls), and linked pre/post-upgrade Blueprint comparison from `Updates`.
6. **Stage 6 — Real Desktop E2E Qualification & Release Maturity (Host-verified in `v36.2.0`):** Separated mocked Polkit unit contracts from `e2e/tests/`, enforced `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` multi-route scroll checks, and added `--fedora-release {44,45}` support to `e2e/vm.py`. Host preflight passes on Fedora 45; full live QEMU VM execution (`test-full --fedora-release 45 --reboot-check`) remains optional manual qualification.

### Post-v36.2.0 Focus

- **Optional live Fedora 45 VM matrix:** Execute `python3 -m e2e.vm test-full --fedora-release 45 --reboot-check` on a host meeting memory/disk requirements to add end-to-end guest artifacts alongside host/CI verification.
- **Pre-epoch tag housekeeping & localization:** Archive historical pre-epoch remote tags (`v37.0.0`–`v50.0.0`) when authorized and expand compiled `.qm` translation bundles beyond the English source inventory.

## v36.2.0 Blueprint — published

Published on 2026-11-18 from `master` commit `584d4ea` (tag `v36.2.0`, [GitHub Release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v36.2.0), [COPR build 11350161](https://copr.fedorainfracloud.org/coprs/loofitheboss/loofi-fedora-tweaks/build/11350161/)) for **`fedora-44-x86_64`** and **`fedora-45-x86_64`**. See [v36.2.0 release notes](docs/releases/RELEASE-NOTES-v36.2.0.md) and [publication evidence](docs/reports/V36.2.0_RELEASE_PUBLICATION.md).

## v36.1.0 Blueprint — published predecessor

Published on 2026-10-24 (commit `647a8f0`, [GitHub Release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v36.1.0), COPR build `11202457`), introducing **My Fedora configuration**: save named selections of installed desktop apps and supported user settings, move data-only `loofi.setup/v1` JSON between computers, show a fresh timestamped comparison, and review source, app, and setting changes in order. Preserves historical `v36.0.0`. Traditional Fedora KDE with DNF5 is the first target; GNOME and Atomic retain their capability limits.

Previous published releases: [v35.0.0 Everyday](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v35.0.0) (2026-10-21, COPR build `11182269`, [publication evidence](docs/reports/V35_RELEASE_PUBLICATION.md)) and [v33.0.1 Concord](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v33.0.1) (2026-10-12). Historical `v33.0.0`, `v34.0.0`, and `v36.0.0` tags are preserved.

## v35.0.0 Everyday — published

Complete everyday application workflows on traditional Fedora KDE with DNF5:
local AppStream discovery, explicit metadata downloads, complete RPM and Flatpak
transaction review, in-app RPM removal, optional source/codec setup, and coherent
recovery after interruption. The existing v34 installation-bound update work is
included. Get Fedora ready extends the existing optional resumable guides.

The release preserves existing route IDs, CLI/JSON shapes, portable profiles,
and history schemas. New transaction evidence is versioned and older evidence
requires a fresh review. GNOME and Atomic retain their existing capability
boundaries; release upgrades remain preparation and guidance.

See [v35 qualification](docs/V35_QUALIFICATION.md). Source and package checks
are separate from exact-RPM native desktop and reboot qualification. The Qt
AT-SPI regression passes with an isolated, corrected QtWidgets build. A
distributed corrected runtime is not yet provided by this candidate. Native
desktop/reboot checks are complementary, risk-based evidence; they do not need
to pass as a blanket release condition. Relevant regression checks, maintained
coverage, catalog/version checks, packaging and RPM build remain the normal
local quality baseline. Known defects and unverified workflows are reported
explicitly. This policy follows the maintainer's October 21, 2026 instruction.

## v34.0.1 Accord — retained implementation baseline

Connect Apps and Updates through installation-bound Flatpak discovery, selected
application review, resolved dependencies, and independent commit verification.
User, system, and named installations remain distinct throughout. Results link
to exact Activity runs and optional existing unused-runtime inspection.

The candidate retains existing route IDs, CLI output contracts, and plan/run
formats. Older unscoped update evidence needs fresh review. No new RPM update
mode, remote management, EOL sweep, automatic cleanup, or unattended operation
is added. The historical v34.0.0 Citadel tag is preserved.

Implementation and automated qualification are tracked in
[Flatpak updates](docs/FLATPAK_UPDATES.md) and
[v34 candidate qualification](docs/V34_QUALIFICATION.md). The published release
remains v33.0.1; the v33-specific VM release exception does not cover v34. The
implementation and signed Flatpak integration pass their checks, but full
automated qualification is blocked by an independently reproduced Qt AT-SPI
scroll-area crash; see the candidate qualification report.

## Completed work delivered in Concord

The three stages below are complete and included in v33.0.1. Their qualification reports retain the version and environment actually tested.

## 1. Reliability and clearer everyday workflows

The working tree hardens older health checks so failed commands and incomplete observations cannot become a green result. Health, CLI, and support export retain explicit source state and limitations. Restore conflicts expose the saved previous value, last verified value, current value, and whether an external change or missing appearance scheme blocks restoration. Storage observations include free inodes, read-only state, and separate `/boot` where available while grouping mounts that share a filesystem. The KDE **Folder workspace** preset uses the existing profile review and verification flow.

DNF5 offline updates, exact app-origin inspection, and guided workflows retain their existing review and verification boundaries. Automated regression coverage is in place for denied authorization, persisted settings, and state interpretation. The disposable Fedora 44 KDE VM flow now covers denied Polkit, app restart with persisted setting and restoration history, and direct DNF configuration readback after restore. Two clean-overlay runs also verified saved guide progress and a Dolphin setting across real guest reboots, followed by independently checked restoration. See the completion report for exact RPM hashes and evidence boundaries.

Alternating fresh-process revision measurements, first-page construction and search fixtures are recorded in the [everyday UX completion report](docs/UX_COMPLETION_2026-10-11.md). The fixed 500-row search meets the 150 ms p95 target; the paired startup fixture found no reproducible regression above 10%. The review dialog passed light/dark/high-contrast, 100–200% scaling and enlarged-text cases on native Wayland and offscreen Qt. These targeted checks do not qualify disk-cache-cold startup, every keyboard workflow or human screen-reader use. Do not treat offscreen tests as physical desktop evidence.

## 2. Deeper troubleshooting and hardware guidance

Health and global search expose exact application-start, network, battery/energy, display/docking, input, and printer symptoms. Each check uses bounded, cancellable local observations, preserves per-field failures and missing-tool limitations, and offers the existing relevant settings or workflow destination. Application troubleshooting selects one exact RPM or Flatpak installation and reads recent error counts only after the user confirms a prior launch attempt. It never starts the selected application. Network troubleshooting separates active link, default routes, resolver configuration, and NetworkManager's reported connectivity; it sends no external test traffic. Hardware guidance reads battery/power, KScreen, input-device/KDE settings, and CUPS metadata without changing devices or queues.

The troubleshooting CLI uses the same versioned profiles and returns text or JSON. Older app and network sessions keep their original profile contract; incompatible comparisons remain not comparable. KDE energy, mouse, touchpad, and printer handoffs check the installed module before opening.

The automated evidence is bounded to its fixtures and data sources. It does not establish behavior on every Wayland setup, physical device, private print job, or real network condition. These are evidence limitations, not required manual checks or release blockers.

## 3. Continuity, printers, and personal workflows

CUPS diagnostics show service state, queue state, and the current user's pending-job count. They store no document names or printer addresses and do not print or modify queues. Existing Health sessions can be explicitly rechecked and compared; unresolved or incompatible evidence stays visible as such. Upgrade preparation now saves the selected target, dated local observations, third-party source IDs, and user-confirmed backup statements. Older observations become stale after a target change, future timestamp, or seven days; backup statements remain user attestations.

The **Folder workspace** preset configures Dolphin to reopen folders and tabs, open external folders in a new tab, and confirm before closing multiple tabs. It uses the regular profile review and independent verification.

Stage completion requires its relevant automated regressions, `just verify`, catalog and packaging checks, and RPM build. Use the isolated Fedora KDE VM suite when a change affects behavior it covers. Fresh-disk and Wayland VM runs remain optional automated checks selected according to change risk. Claims for GNOME, Atomic, physical hardware, and assistive technology are limited to the automated evidence available; no manual qualification is required for completion or release.

## v33.0.1 Concord — clearer, more connected interface

Implementation is published in v33.0.1. Overview leads with CPU, RAM, GPU, and storage before details, maintenance, next steps, guides, and introductory content. Tweaks combines Settings and Profiles, labels each setting's scope and verification state, preserves an editable profile draft across subview changes, and only reviews a successfully saved copy. Apps uses Catalog, Installed, and Sources tabs, with a filter-independent selected-app view and exact scope in the shared review dialog. Operations retain their name, origin, and return path across navigation; completed results keep their own status and link to Activity only when a real run ID exists.

Compatibility boundaries remain unchanged: route IDs, CLI/JSON contracts, portable profile format, history schema, and OperationController/Action Center execution ownership. Automated qualification is recorded below and in [the v33 qualification report](docs/V33_QUALIFICATION.md). The package version advances to 33.0.1 because the historical v33.0.0 tag names Bastion.

### v33 qualification record

- Focused UI and workflow regressions: passed; stable native control and runner contracts have regression coverage.
- `just verify`: passed, 5,382 tests and 2,154 subtests, 33 skipped, 85.49% coverage. Package manifest checks and RPM build passed.
- Historical v33.0.0 candidate Fedora 44 KDE/X11 VM `just test-full`: passed, 9 tests and 2 intentionally skipped reboot checkpoints. A second clean-overlay `just test-full-reboot` passed 10 tests before reboot and 1 afterward, each with 1 intentional phase skip. Guest boot IDs changed, persisted settings/guide state survived, and restoration was independently checked; owned guest stopped and overlay restored.
- Layout, theme, scaling: 1,008 captures passed with active guide controls. Search p95: 45.37 ms for 500 rows. Twenty paired startup measurements: median −5.63% against `a62f6e7`, with no reproducible regression above 10%.
- Physical desktop hardware and human screen-reader use: not run; not inferred from automated evidence.

- Exact v33.0.1 VM runs 38178492268 and 38178492259 failed; the latter recorded a guest Qt6Gui crash. Publication used a maintainer-authorized VM exception. All other canonical release jobs passed; the crash remains unresolved.

## Published releases

- **v33.0.1 Concord** — connected Overview, Tweaks, Apps, and operation context. [Release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v33.0.1); [publication evidence](docs/reports/V33.0.1_RELEASE_PUBLICATION.md).

- **v32.8.0 Guide** — resumable everyday workflows, guide discovery, saved progress, and read-only CLI inspection. [Release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v32.8.0); its [qualification report](docs/GUIDE_VERIFICATION.md) is a dated record for that release, not evidence for later changes.
- **v32.7.0 Routine** — installation comparisons, Health storage guidance, DNF5 restart advice, precise next-step navigation, and profile comparisons. [Release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v32.7.0).
- **v32.6.0 Personal** — broader RPM app discovery, editable profile copies, DNF source overview, and reviewed KDE controls. [Release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v32.6.0).
- **v32.5.0 Companion** — personal profile library, Flatpak access explanations, saved Health comparisons, screen-sharing diagnostics, and Fedora upgrade preparation. [Release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v32.5.0).

Earlier release history and qualification reports remain available in the [changelog](CHANGELOG.md) and `docs/`.

## Product boundaries

Keep background monitoring while views are hidden, mesh/network sharing, AI features, and a plugin marketplace out of scope. Direct battery charge-limit control, display changes, driver replacement, automatic repair, and unattended troubleshooting are also out of scope. Expand GNOME and Atomic support only when the affected workflows can be qualified.
