# Changelog

## [39.2.0] - 2026-12-29 - "Harmony"

- **Controls, Borders & Scaling (100–200%):** Fix header `Guide:` menu-button text overlap with a clean divider and elision, unify subtle surface outlines vs interactive control borders, style `QComboBox` popups, `QCheckBox`/`QRadioButton` indicators, and Tweaks `Settings`/`Profiles` active toggles, deduplicate `base.qss`, and remove obsolete `.qss.bak` files.
- **Overview & Everyday UX Clarity:** Replace raw update/activity/desktop slugs (`system: up_to_date (0)`, `set-kde-translucency`, `kde`) with readable copy, align margins across routes, add hairline dividers in `Next steps` and `Maintenance`, make `Everyday guides` compact, and expand `Health` symptom cards to 3 columns on wide screens.
- **Bug Fixes & Scaling Hardening:** Fix `SecurityTab.log()` crash (`'QPlainTextEdit' object has no attribute 'append'`) with inline Firewall status feedback, replace rigid `setFixedSize` clipping in dialogs and notifications, render notifications as plain text, remove `utils.audit` deprecation warnings in tests, and verify `QToolButton::menu-button` clearance across 1,044 multi-scale offscreen states.
- **Swedish Localization (`sv`):** Expand `sv.ts` and recompile `sv.qm` across Overview, Everyday guides, Hardware strip, Notifications, and Fingerprint enrollment.
- [Release notes](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/releases/RELEASE-NOTES-v39.2.0.md) and [GitHub Release v39.2.0](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v39.2.0).

## [39.1.0] - 2026-12-18 - "Harmony"

- Put compact hardware trends, recommendations and quick actions first. Share local samples between Overview and Health and separate slow probes from interactive refreshes.
- Find settings and symptoms with everyday phrases. Compare verified values with Loofi standards and follow a previous change to Activity.
- Adapt portable Blueprints to a computer, compare chronological revisions and restore a revision without applying system changes.
- Render large catalogs progressively. Keep app selections across filters and distinguish missing or stale update sources from current results.
- Replace the fixed coverage threshold and mandatory VM qualification with focused tests, independent package checks and explicit release evidence.

## [38.1.0] - 2026-12-16 - "Nexus"

- Add supported desktop goals to Smart Start and show the evidence behind Overview suggestions.
- Save unfinished profile selections locally. Request fresh approval for remaining changes after a restart and keep deferred settings available.
- Connect local insights to active Blueprint comparisons, scoped Flatpak details and specific update records. Preserve uncertainty when observations are incomplete.
- Add comparison measurements and a Fedora 45 VM release check covering application restart, real guest reboot and verified offline updates. The candidate RPM passed the Fedora 45 KDE Wayland reboot checks.

## v37.1.0 — Nexus (2026-12-11)

- Promoted `FedoraReleasePolicy.fedora45_qualified()` as runtime default (`44`/`45` supported, `46-preview` preview) and configured `fedora-45-x86_64` alongside `fedora-44-x86_64` in release and COPR pipelines.
- Fixed `MaintenanceTrendAnalyzer` incomplete/failed/cross-producer false resolution, introduced unified Qt-free `SystemContextService` (`core/context/`), and retired dead legacy modules (`core/home/*`, Atlas v4 wizards, `HealthScoreManager`, `SmartLogViewer`).
- Added local deterministic `InsightsEngine` (`core/insights/`) powering **Overview** next steps and `--cli insights [--json]`, plus AST `direct-pkexec` boundary checks, `LC_ALL=C` probes, platform/maintenance caching, suspended NVIDIA dGPU guards, and parallel tweak snapshots.
- Delivered **Blueprint 2.0**: promoted **Blueprint** to a primary Everyday sidebar destination (7 items), preserved 100% `loofi.setup/v1` compatibility while adding opt-in `loofi.setup/v2`, library v2 lineage & active drift reference, saved-setup diffs, external-change drift attribution, RPM-vs-Flatpak conflict detection, selective restore planning, and `setup diff|drift|history|export` CLI commands.
- Updated Plasma 6 KWin scripting, `plasma-login-manager`, F45 DNF5 repo paths, `kscreen-doctor --json`, hybrid GPU sysfs, NVMe/Btrfs probes, non-causal subsystem troubleshooting correlation, 1-click **System Check & Trends** in Health, and Swedish (`sv.qm`) localization via `QTranslator`.
- Published on GitHub and Fedora COPR ([build 11476727](https://copr.fedorainfracloud.org/coprs/loofitheboss/loofi-fedora-tweaks/build/11476727/)) for both `fedora-44-x86_64` and `fedora-45-x86_64`.
- [Release notes](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/releases/RELEASE-NOTES-v37.1.0.md) and [publication evidence](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/reports/V37.1.0_RELEASE_PUBLICATION.md).

## v36.2.0 — Blueprint (2026-11-18)

- Published on GitHub and Fedora COPR ([build 11350161](https://copr.fedorainfracloud.org/coprs/loofitheboss/loofi-fedora-tweaks/build/11350161/)) for both `fedora-44-x86_64` and `fedora-45-x86_64`.
- Stabilized Qt/AT-SPI scroll-area ownership (`owns_scroll = True`), removed the `.copr/Makefile` `%check` bypass, and enforced `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` multi-route shell checks.
- Streamlined Overview (task-first + collapsible hardware monitor), added current-vs-target comparison in Tweaks, side-by-side Blueprint diff cards, inline Activity recovery banners, and pre/post-upgrade Blueprint links in Updates.
- Qualified Fedora 45 release policy (`FedoraReleasePolicy.fedora45_qualified()`), added KDE Touchpad Natural Scroll and Dolphin Browse Through Archives (84 controls), added `--fedora-release {44,45}` to `e2e/vm.py`, and retired orphaned compatibility shims (`core/profiles/*`, `ui/logs_tab.py`, `ui/performance_tab.py`, `cli/action_plans.py`, `core/diagnostics/gaming_audit.py`).
- [Release notes](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/releases/RELEASE-NOTES-v36.2.0.md) and [publication evidence](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/reports/V36.2.0_RELEASE_PUBLICATION.md).

## v36.1.0 — Blueprint (2026-10-24)

- Added **My Fedora configuration** for portable `loofi.setup/v1` app and desktop-setting setups, fresh comparison, reviewed execution order, and read-only `setup` CLI commands.
- Added RPM installation metadata details, exact-package comparison removal, and searchable tweak profiles.
- [Release notes](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/releases/RELEASE-NOTES-v36.1.0.md).

## v35.0.0 — Everyday (2026-10-21)

- Local AppStream application search and separately reviewed catalog package updates.
- Complete RPM installation/removal and installation-bound Flatpak transactions.
- Optional Get Fedora ready, pinned Flathub/RPM Fusion sources and reviewed codecs.
- Consistent saved results and read-only rechecks; no automatic mutation resume.
- Risk-based release checks, with native matrices optional and Qt limitations disclosed.
- [Release notes](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/releases/RELEASE-NOTES-v35.0.0.md).

## v33.0.1 — Concord (2026-10-12)

- Published on GitHub and Fedora 44 COPR (build 11109761).
- Put core resource readings first; combine Settings and Profiles; organize Apps as Catalog, Installed, and Sources.
- Preserve operation origin, exact result and return navigation; retain public CLI/profile/state contracts.
- Document the explicitly waived VM E2E gate and unresolved guest Qt6Gui crash.
- [Complete current release history](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/CHANGELOG.md) and [publication evidence](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/reports/V33.0.1_RELEASE_PUBLICATION.md).

## v32.8.0 — Guide (2026-10-11)

- Resumable everyday guides, saved progress, searchable discovery, and read-only CLI inspection.


## v30.2.0 — Comfort (2026-10-01)

- Add four KDE click/scroll settings and two GNOME clock settings, for fourteen catalog controls.
- Restore the latest eligible verified Loofi tweak change through explicit confirmation and separate verification.
- Block drift, later attempts, consumed restores, removed choices, and missing history; preserve exact valid numeric values.
- Preserve source-bound restoration and separate physical qualification from automated results.

## v30.1.0 — Personalize (2026-09-24)

- Present Home, Apps, Tweaks, Health, and Updates as the five primary destinations.
- Add eight state-backed desktop/power controls and independent readback.
- Move everyday storage maintenance to Health and preserve saved routes/action IDs.

## v29.0.1 — Utility (2026-09-15)

- Replaced the maintenance-oriented shell with Home, Install, Tune, Fix, and Update.
- Added a shared task catalog, source-aware app bundles, editable Tune profiles, symptom-first Fix, and state-driven Update cards.
- Removed legacy queue execution while retaining the internal orchestrator as the single mutation authority.
- Preserved schema-v4 history and redirected old Changes links to Activity & Recovery.
- Preserved the historical v29.0.0 tag and used v29.0.1 as the unambiguous Utility release identity.

## v28.0.3 — Ease (2026-09-14)

- Added direct in-page system and Flatpak updates with compact confirmation and automatic verification.
- Synchronized schema-v4 action state and kept physical/manual qualification as explicitly recorded supplementary evidence.
- Public release evidence: [v28.0.3 release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v28.0.3).

## v28.0.2 — Ease (2026-09-14)

- Focused patch release for the battery-service review fixes from PR #40.
- Advertise only the implemented standard sysfs battery backend; remove the unused HP BIOS support path.
- Route service cleanup through validated `PrivilegedCommand` builders for disablement, unit removal, daemon reload, and failed-state reset.
- Fail closed on non-zero command results, timeouts, and operating-system errors, with regression coverage for each branch and command validation.
- Local deterministic verification records 4,804 passed, 73 skipped, and 830 subtests passed with 86.64% repository-wide coverage against the maintained 85% gate.
- Public release evidence: [v28.0.2 release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v28.0.2).

## v28.0.1 — Ease (2026-09-14)

- Centralize Fedora release support and typed DNF, rpm-ostree, bootc, and unknown backend decisions.
- Publish independent, cancellable update-source results with bounded concurrency, per-source retry, atomic persistence, and retained prior observations after probe failure.
- Distinguish empty, partial, corrupt, and future-schema history and add bounded Activity & Recovery continuation cursors.
- Make fresh update sources open a direct review path and build action search from the active Action Center catalog with order-independent task language.
- Add plain-language checked-result and next-step facts and isolate the test suite from user XDG state.
- Local deterministic verification records 4,790 passed and 73 skipped tests with 87% repository-wide coverage.
- Public release evidence: [v28.0.1 release](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v28.0.1).

## v27.0.1 — Core (2026-09-13)

- Consolidated the application into five desktop-neutral destinations.
- Added immutable capability-aware Fedora platform detection and fail-closed
  readiness states.
- Routed persistent changes through the reviewed Action Center lifecycle.
- Replaced the duplicate application marketplace with a native software-center
  handoff.
- Removed the public specialist suite, local API/daemon, and Flatpak
  distribution bundle.
- Automated qualification: 4,780 passed, 73 skipped, 0 failed; 86.94%
  maintained-surface coverage against an 85% gate. Repository-wide 90% and
  physical/manual qualification are deferred.

The historical v27.0.0 Marketplace Enhancement entry below is preserved for
lineage; v27.0.1 is the current Core release.

## v23.0.2 — Compass

- Added six bounded troubleshooting profiles and one explicit guided
  Troubleshoot experience on the existing diagnostics route.
- Added explicit CLI collection, authenticated retrieval-only API endpoints,
  and Support Bundle v13 troubleshooting export.
- Kept related changes conservative, evidence states explicit, and all
  mutation authority outside the troubleshooting domain.
- Completed the hardened daemon's private systemd runtime and XDG state paths
  while retaining strict system and read-only home protection.

**Test Suite**: Fedora 44 qualification passed 7,007 tests, 61 skips, 1,184
subtests, and 86.26% coverage. Exact GitHub release, attestations, CI, CodeQL,
COPR build `10788467`, signed packages, clean Fedora 44 installation, and
real-host daemon readback also passed. Fresh Atomic/Kinoite and manual
keyboard/audible Orca journeys remain authorized skips and are not claimed.

## v22.0.0 — Alignment

- Made COPR success, repository availability, clean installation, and exact
  version readback separate mandatory release gates.
- Split the canonical 81-route catalog into destination-owned records without
  changing routes, aliases, favorites, or persisted state.
- Added fixed, non-privileged Discover and KDE KCM handoffs with truthful
  unavailable and manual fallbacks.
- Reduced visual decision density across Home, Action Center, Specialist
  Tools, System Check, and Activity.
- Closed Flatpak detection, bounded shutdown, RPM dependency, SecretStore,
  credential-redaction, and expanded accessibility gaps.

**Test Suite**: Fedora 44 qualification passed 6,909 tests, 61 skips, 1,079
subtests, and 86.65% coverage. Canonical GitHub CI passed 6,846 tests, 124
platform-driven skips, the same 1,079 subtests, and 86% coverage. Exact GitHub
release, attestations, COPR build `10783672`, clean Fedora 44 GUI/API/daemon
install, and physical Wayland/AT-SPI readback also passed.

## v21.0.0 — Resolve

- Connected Home, application review, System Check, Action Center, and Activity
  into one See, Understand, Review, Apply, and Verify journey.
- Added deterministic application-owned cleanup for shell resources.
- Added state-driven local views, grouped Specialist Tools, and consistent
  Settings feedback.
- Strengthened responsive, keyboard, RTL, Wayland, X11, high-contrast, and
  assistive-technology behavior while preserving all stable contracts.

**Test Suite**: 6,863 passed, 61 skipped, 1,057 subtests, and 86.57% coverage,
with exact GitHub release, COPR build, and clean Fedora 44 install readback.

## v20.0.0 — Continuity

- Added the Trusted Change Journal across Action Center, DNF5, rpm-ostree,
  Flatpak, fwupd, and Loofi records.
- Added exact offline DNF5 transaction recovery and exact rpm-ostree rollback
  planning with changed-boot verification.
- Added Activity & Recovery UI, CLI, authenticated read-only API, and bounded
  support-bundle evidence.
- Removed executable legacy undo commands and closed remaining direct CLI
  mutation paths behind Action Center plans.
- Replaced the global Standard/Advanced selector with always-discoverable
  Specialist Tools.

**Test Suite**: 6,822 passed, 68 skipped, 1,057 subtests, and 86.10% coverage,
with lint, typing, architecture, packaging, release-document, and UI gates.

## v19.0.0 — Steward

- Added a PyQt-free `core.system_check` domain with immutable finding, evidence,
  comparison, and handoff contracts.
- Added one explicit, bounded quick check flow from Home and a canonical System
  Check page that refreshes from persisted state after completion.
- Added read-only API surface for check history, findings, and comparison data with
  a cancellable execution path.
- Added compatibility and safety fixes for unknown schemas, invalid mappings, and
  atomic migration behavior.
- Added richer release-readiness and startup duration evidence for both startup and
  health execution.

**Test Suite**: local release gates passed with 6,882 tests, 68 skipped, 1,032
subtests, and 86.26% coverage. See the release evidence set for full readback
and artifact status.

## v18.0.0 — Haven

- Projected all 80 stable routes from one data-only product catalog while
  preserving route IDs, aliases, favorites, and lazy loading.
- Classified 56 first-party Action Center definitions by operation, Fedora
  variant, reboot policy, and affected resources.
- Routed GUI, CLI, daemon, automation, and agent host changes through Action
  Center. Background actors may create plans but cannot confirm or execute them.
- Added Action Center schema v3 with atomic v1/v2 migration and read-only
  handling for unknown future schemas.
- Retired public Marketplace distribution and external Python execution.
  Existing third-party directories remain untouched and exportable; local
  profiles remain data-only.
- Added Secret Service storage with session-only fallback and tightened the
  loopback-only Web API with token issuance limits, rotation, and revocation.
- Passed the local suite with 6,796 tests, 68 skipped, and 86.24% coverage.
- Published the exact-commit GitHub release and verified checksums, SBOM,
  provenance, COPR build `10764217`, and a clean Fedora 44 installation.

## v17.0.0 — Assurance

- Added eight single-action definitions for independent Fedora, Flatpak, and
  firmware updates, application install/remove, cleanup, and recovery points.
- Added exact plan-aware verification and durable `awaiting_reboot` runs for
  Atomic Fedora and reboot-requiring firmware.
- Added atomic schema-v2 migration while retaining readable v1 history and
  future-schema read-only safety.
- Converted the five canonical GUI and legacy-CLI flows to plan creation with
  separate explicit apply confirmation.
- Removed system and profile mutations from the Web API; token issuance is its
  only mutating method.

## v16.0.0 — Clarity

- Replaced crowded application-level tab rows with responsive, full-label section navigation.
- Unified Standard and Advanced pages around one scaffold and one shared component language.
- Added semantic system, dark, light, and high-contrast themes without changing structural layout.
- Validated the real application shell across supported sizes, font scales, input paths, and accessibility surfaces.
- Preserved stable routes, state, Action Center, Traditional/Atomic, CLI, API, daemon, IPC, and plugin contracts.

## v15.0.0 — Essentials

- Reorganized Standard mode into six destinations with one canonical Home and one policy-backed search surface.
- Added true top-level lazy loading and conditional startup services; startup host probes, timers, and worker threads are eliminated.
- Added five guided workflows while keeping Action Center as the only plan/run/verify surface.
- Added Standard/Advanced migration and logical core/specialist discovery without splitting the base RPM.
- Preserved v14 routes, state, Traditional/Atomic behavior, CLI, API, daemon, IPC, and Action Center contracts.

## v14.0.0 — Helm

- Added expiring, digest-bound Action Center plans and separately verified runs.
- Added a deny-by-default catalog for package-cache cleanup, failed-service restart, and fstrim.
- Added cross-process mutation leasing and fail-closed interrupted-run recovery.
- Added authenticated read-only plan/run API endpoints and Support Bundle v10.
- Hardened state restores, health-timeline locking, exact-tag releases, commit-bound SRPMs, Fedora 44 CI/COPR, and Flatpak 6.10 smoke tests.

<!-- markdownlint-configure-file {"MD032": false, "MD036": false, "MD060": false} -->

Version history highlights for Loofi Fedora Tweaks.

For the complete changelog with all changes, see [CHANGELOG.md](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/CHANGELOG.md) in the repository.

---

## Current Release

### v23.0.2 "Compass" (2026-07-29)

Compass passed the available regression, trust-boundary, package, and
Traditional Fedora gates. Canonical CI and CodeQL, the annotated tag, eight
release assets, checksums, SBOM, provenance, attestations, COPR build
`10788467`, a clean Fedora 44 install, and a real Fedora 44 host daemon
readback passed independently. Fresh Atomic/Kinoite and manual
keyboard/audible Orca journeys remain explicitly unverified. Fedora 45
remains preview-only.

---

### v10.0.0 "Waypoint" (2026-07-01)

**Release Upgrade Assistant & Guided UX** with Fedora 44 stable readiness, Fedora 45 preview planning, command previews, verification, and support bundle export.

**Key Changes:**
- Added Upgrade Assistant entry points from Home and Maintenance
- Expanded Fedora 45 preview checks for repo config relocation, Python 3.15 packaging risk, IPv6-mostly NetworkManager behavior, Podman 6, Atomic Flatpak filtering, RPM/OpenSSL/certificate compatibility, and KDE/PackageKit-DNF5 consistency
- Added CLI commands for `readiness plan`, `readiness explain`, and `readiness export`
- Updated Support Bundle v6 with release plan, target changes, update preview, action history, and redacted package/repo health details
- Regenerated user guide and wiki screenshots from the v10 PyQt UI

**Test Suite**: Local release gates passed with 7,397 tests, 48 skipped, lint/typecheck clean, packaging check clean, and 84.11% coverage.

---

### v8.1.0 "Breeze" (2026-05-13)

**Focused UI/UX redesign** with an airy desktop layout, five-area default sidebar, clearer page headers, and responsive Wayland/fractional-scaling behavior.

**Key Changes:**
- Replaced the crowded default sidebar with Home, Software & Updates, System & Hardware, Network & Security, and Desktop & Settings
- Kept AI Lab, Agents, Automation, Logs, Community, Teleport, Virtualization, Gaming, Performance, Profiles, Extensions, Snapshots, and Loofi Link available through search, favorites, direct routes, and Advanced mode
- Added shared layout primitives for page headers, sections, action rows, route cards, and adaptive grids
- Updated dark, light, and high-contrast themes with calmer spacing, selected states, card borders, and text wrapping rules
- Made startup honor saved/system theme selection
- Regenerated user guide and wiki screenshots from the redesigned PyQt UI

**Test Suite**: Local release gates passed with 7,378 tests, 48 skipped, lint/typecheck clean, and 84%+ coverage.

---

### v8.0.0 "Beacon" (2026-05-12)

**Navigation-first UX and reliability release** focused on route-aware navigation, visual clarity, safety hardening, and packaging trust.

**Key Changes:**
- Added a central `core/navigation` route manifest for plugin and subroute IDs such as `maintenance:updates`, `system-monitor:processes`, and `security:privacy`
- Refactored command palette, quick actions, dashboard task cards, and Favorites v2 to use stable route IDs
- Improved breadcrumbs, sidebar status signals, collapsed sidebar behavior, task cards, and semantic icon coverage
- Hardened ActionExecutor, web API execution, and profile snapshot pre-apply command validation with a shared allowlist policy
- Strengthened packaging and release gates for RPM import checks, sdist/wheel contents, assets, translations, entry points, and 82% coverage
- Published GitHub release assets and COPR build `10451968` for Fedora 44

**Test Suite**: CI, CodeQL, Dependency Graph, branch Auto Release Pipeline, and tag Auto Release Pipeline passed for `c13a94f`; local release checks passed with 84%+ coverage.

---

### v2.8.0 "API Migration Slice 4" (2026-02-26)

**Policy and validator hardening release** focused on privileged pathway validation, fail-closed IPC safety, and workflow/release-state consistency.

**Key Changes:**
- Completed policy inventory and validator coverage mapping for privileged daemon pathways
- Tightened validator checks with deny-by-default behavior for malformed privileged payloads
- Added focused gate regressions for `check_fedora_review` local override and CI-blocked override paths
- Synchronized release metadata across roadmap, race-lock, run-manifest, memory-bank, and docs
- Updated runtime/package version alignment to `2.8.0`

**Test Suite**: Targeted hardening suite `98 passed`; focused Windows-safe validation subset `174 passed, 14 skipped`

---

### v2.7.0 "API Migration Slice 3" (2026-02-25)

**API migration completion release** focused on release-flow alignment, cross-platform packaging reliability, and documentation synchronization.

**Key Changes:**
- Completed API migration slice and workflow activation updates for v2.7.0
- Hardened packaging scripts (`build_flatpak.sh`, `build_appimage.sh`, `build_sdist.sh`) with CRLF-safe version parsing
- Fixed Windows compatibility issues in monitor/process username resolution paths
- Updated release documentation: CHANGELOG, release notes, roadmap, README, and wiki pages
- Linux validation run completed successfully (`7095 passed, 102 skipped`)

**Test Suite**: 7k+ tests exercised in Linux validation for release readiness

---

### v46.0.0 "Navigator" (2026-02-17)

**Navigation clarity release** focused on taxonomy consistency and release packaging alignment.

**Key Changes:**
- Sidebar categories standardized to technical groups (`System`, `Packages`, `Hardware`, `Network`, `Security`, `Appearance`, `Tools`, `Maintenance`)
- Tab metadata categories/orders aligned with registry definitions
- Command palette category grouping aligned with sidebar taxonomy
- Release pipeline gate fixes (workflow specs + race-lock alignment)
- Release assets published: RPM, Flatpak, and source tarball

**Test Suite**: 5,936 collected (5,901 passed, 35 skipped)

---

## Recent Releases

### v41.0.0 "Coverage" (2026-02-15)

**Test coverage push release** with zero production code changes. Coverage raised from 74% to 80%+ and CI pipeline hardened.

**Key Changes:**
- Coverage raised from 74% to 80%+ (30,653 stmts, 6,125 missed)
- 23 test files created or expanded (~1,900 new tests, 5,894 total)
- `dorny/test-reporter` renders JUnit XML as GitHub check annotations
- RPM post-install smoke test gates every release build
- Coverage threshold bumped from 74 to 80 in ci.yml, auto-release.yml, coverage-gate.yml

**Test Suite**: 5,894 tests collected, 80% coverage

---

### v40.0.0 "Foundation" (2026-02-14)

**Security hardening release** with subprocess timeout enforcement, shell injection elimination, and privilege escalation cleanup.

**Key Changes:**
- Added explicit `timeout=` parameters to all subprocess calls
- Refactored all `pkexec sh -c` calls to atomic commands
- Replaced all `sudo dnf` messages with `pkexec dnf`
- Converted 21 f-string logger calls to `%s` formatting
- Fixed 141 silent exception blocks to log errors
- Hardcoded `dnf` references replaced with `SystemManager.get_package_manager()`

**Test Suite**: 4,329 tests passing (up from 4,326)

---

### v39.0.0 "Prism" (2026-02-14)

**Services layer migration release** with zero deprecated imports, zero inline styles, zero DeprecationWarnings.

**Highlights:**
- 27 production + 13 test file imports migrated from `utils.*` to `services.*`
- 175+ `setStyleSheet` calls replaced with `setObjectName` + QSS rules across 31 UI files
- 9 deprecated shim modules removed
- ~600 new QSS rules in both dark and light themes

**Test Suite**: 4,367 tests passing

### v38.0.0 "Clarity" (2025-07-22)

**UX polish release** with theme correctness, Doctor tab rewrite, and new UI features.

**Highlights:**
- Doctor Tab rewrite using modern patterns
- Dynamic username on Dashboard
- All 16 Quick Actions wired
- Theme correctness (14 inline styles → objectNames)
- Undo button in status bar
- Toast notification system
- Output toolbar (Copy/Save/Cancel)
- Risk badges (LOW/MEDIUM/HIGH)
- ~200 new QSS rules for both dark and light themes

**Test Suite**: 4349 tests passing

### v37.0.0 "Pinnacle" (2025-07-21)

**Feature expansion release** with smart updates, extension management, and backup wizard.

**New Features:**
- Smart Update Manager (schedule updates, rollback, preview)
- Extension Manager (GNOME/KDE extensions)
- Flatpak Manager (audit, orphans, cleanup)
- Boot Configuration Manager (GRUB, kernels)
- Wayland Display Manager (fractional scaling)
- Backup Wizard (Timeshift, Snapper, restic)
- Risk Registry (centralized risk assessment)

**New Tabs**: Extensions, Backup (26 → 28 tabs)

**Test Suite**: 76 new tests

### v35.0.0 "Fortress" (2025-07-19)

**Security hardening release** with timeout enforcement and structured audit logging.

**Security Features:**
- Subprocess timeout enforcement (all calls have mandatory timeouts)
- Structured audit logging (JSONL format, auto-rotation)
- Granular Polkit policies (7 purpose-scoped files)
- Parameter validation (`@validated_action` decorator)
- CLI `--dry-run` and `--timeout` flags

**Test Suite**: 54 new tests

### v34.0.0 "Citadel" (2025-07-18)

**Polish-only release** with light theme fix and stability hardening.

**Improvements:**
- Light theme completely rewritten (Catppuccin Latte palette)
- CommandRunner hardened (timeouts, terminate→kill escalation)
- Zero subprocess in UI (extracted to utils/)
- 21 silent exceptions fixed (all now log with `exc_info=True`)
- Accessibility (314 `setAccessibleName()` calls)

**Test Suite**: 4061 tests passing (85 new tests)

### v33.0.0 "Bastion" (2025-07-17)

**Type safety release** with full mypy compliance.

**Fixes:**
- 163 mypy type errors → 0
- All test failures resolved (3958 tests passing)
- Fixed SecurityTab static method calls
- Fixed pulse.py upower parsing

### v32.0.0 "Abyss" (2026-02-13)

**Visual redesign release** with new "Loofi Abyss" color palette.

**New:**
- Complete visual redesign (Abyss dark/light themes)
- Activity-based category navigation (10 → 8 categories)
- Category emoji icons
- Sidebar collapse toggle
- Explicit category sort order

**Changed:**
- QSS rewrite for both themes (~560 lines each)
- 26 tab locations reorganized
- All inline colors migrated to Abyss palette

---

## Version History (v25.0.0 - v31.0.0)

### v31.0.0 "Smart UX" (2026-02-13)

- Smart table visibility fixes
- Empty state rows for all tables
- Explicit item foreground coloring
- QSS table styling improvements

### v30.0.0 "Distribution & Reliability" (2026-02-13)

- Distribution improvements
- Reliability enhancements
- Stability fixes

### v29.0.0 "Usability & Polish" (2026-02-13)

- Usability improvements
- UI polish and refinements
- Error handling enhancements

### v28.0.0 "Workflow Contract Reset" (2026-02-12)

- Workflow system overhaul
- Contract marker implementation
- Pipeline improvements

### v27.0.0 "Marketplace Enhancement" (2026-02-12)

**Plugin Marketplace release**

**New:**
- Plugin marketplace with CDN-first signed index
- Plugin installer with integrity verification
- Plugin sandboxing and permission enforcement
- Plugin dependency resolution
- Auto-update service
- Ratings and reviews support

### v26.0.0 "Teleport" (2026-02-11)

**State capture and restore**

**New:**
- State Teleport tab (workspace capture/restore)
- Workspace snapshot management
- Export/import workspace profiles

### v25.0.0 "Mesh" (2026-02-10)

**Mesh networking release**

**New:**
- Loofi Link tab (mesh networking)
- mDNS discovery (Avahi)
- Clipboard sync across devices
- File drop between Loofi instances

---

## Development Milestones

| Version | Codename | Date | Milestone |
|---------|----------|------|-----------|
| v41.0.0 | Coverage | 2026-02-15 | 80% coverage, 5894 tests |
| v40.0.0 | Foundation | 2026-02-14 | Security hardening complete |
| v38.0.0 | Clarity | 2025-07-22 | UX polish, 4349 tests |
| v37.0.0 | Pinnacle | 2025-07-21 | 28 tabs, backup wizard |
| v35.0.0 | Fortress | 2025-07-19 | Audit logging, timeout enforcement |
| v34.0.0 | Citadel | 2025-07-18 | 4061 tests, 74% coverage |
| v33.0.0 | Bastion | 2025-07-17 | Zero mypy errors |
| v32.0.0 | Abyss | 2026-02-13 | Abyss theme, 8 categories |
| v27.0.0 | Marketplace | 2026-02-12 | Plugin marketplace |
| v25.0.0 | Mesh | 2026-02-10 | Loofi Link networking |

---

## Statistics

**Current (v2.9.0):**
- **Tests**: Targeted hardening suite (`98 passed`) and focused regression subset (`174 passed, 14 skipped`)
- **Coverage threshold gate**: 77% (CI/auto-release)
- **Tabs**: 28
- **Run modes**: GUI, CLI, daemon, Web API

**Historical snapshot (v41.0.0):**
- **Tests**: 5,894 collected
- **Coverage**: 80%
- **Test files**: 193
- **Tabs**: 28
- **Utils modules**: 106
- **CLI commands**: 40+
- **Lines of code**: ~55,000

---

## Release Naming

Each major/minor release has a thematic codename:

- **v41**: "Coverage" — Test coverage milestone
- **v40**: "Foundation" — Core stability
- **v39**: "Prism" — Services migration
- **v38**: "Clarity" — UX refinement
- **v37**: "Pinnacle" — Feature completeness
- **v35**: "Fortress" — Security hardening
- **v34**: "Citadel" — Quality gates
- **v33**: "Bastion" — Type safety
- **v32**: "Abyss" — Visual identity

---

## Future Roadmap

See [ROADMAP.md](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/ROADMAP.md) for:
- Planned features
- Version targets
- Development phases
- Long-term vision

---

## Full Changelog

For detailed release notes and complete changelogs:

- **Repository**: [CHANGELOG.md](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/CHANGELOG.md)
- **Release Notes**: [docs/releases/](https://github.com/loofiboss-bit/loofi-fedora-tweaks/tree/master/docs/releases)
- **GitHub Releases**: [Releases page](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases)

---

## Next Steps

- [Installation](Installation) — Install latest version
- [Getting Started](Getting-Started) — Learn what's new
- [Contributing](Contributing) — Contribute to next release
