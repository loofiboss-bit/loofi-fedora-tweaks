# Loofi Fedora Tweaks 37.1.0 “Nexus”

Loofi Fedora Tweaks **37.1.0 "Nexus"** evolves the control center from standalone
utilities into a cohesive, context-aware Fedora Linux companion — targeting
**Fedora 45 & KDE Plasma 6** as the primary reference platform while preserving
Fedora 44 compatibility, GNOME/Atomic/bootc capability boundaries, and strict
Action Center verification guarantees.

## Highlights

- **Fedora 45 Default & Architectural Consolidation:**
  - Promoted `FedoraReleasePolicy.fedora45_qualified()` as the runtime default
    (`44` & `45` supported, `46-preview` preview) and enabled `fedora-45-x86_64`
    alongside `fedora-44-x86_64` in release and COPR workflows.
  - Fixed `MaintenanceTrendAnalyzer` incomplete, failed, and cross-producer
    snapshot false-resolution bugs with backward-compatible `HealthSnapshot`
    metadata.
  - Added a unified Qt-free read-only `SystemContextService` (`core/context/`)
    and deleted dead legacy modules (`core/home/*`, Atlas v4 wizards,
    `HealthScoreManager`, `SmartLogViewer`), reducing tracked code by over
    2,100 net lines.
- **Local Deterministic System Insights:**
  - Added an explainable, local-only `InsightsEngine` (`core/insights/`) that
    powers **Overview** next steps and the read-only
    `loofi-fedora-tweaks --cli insights [--json] [--category ...]` command.
  - Every insight explains *why* it appears, the exact evidence and freshness,
    the expected benefit, and the owning route — with no external AI, no
    background daemon, and no arbitrary health scores.
- **Blueprint 2.0 (Configuration Intelligence):**
  - Promoted **Blueprint** (`My Fedora configuration`) to a first-class
    **Everyday** sidebar destination (7 primary items).
  - Preserved 100% `loofi.setup/v1` compatibility while adding opt-in
    `loofi.setup/v2` (`sources` allowlist & `origin` metadata), local library v2
    version lineage and active drift references, side-by-side saved-setup diffs,
    external-change drift attribution, RPM-vs-Flatpak duplicate conflict
    detection, selective restore planning, and `setup diff|drift|history|export`
    CLI subcommands.
- **Fedora 45 / KDE Plasma 6 & Smart Troubleshooting:**
  - Updated KWin scripting to Plasma 6 APIs, added `plasma-login-manager` and
    Fedora 45 DNF5 repo path support, fixed `kscreen-doctor --json`, hybrid GPU
    sysfs detection, NVMe temperature parsing, and read-only Btrfs diagnostics.
  - Upgraded **Health** with 1-click **System Check & Trends** navigation,
    subsystem-matched non-causal change correlation notices, slow-unit boot
    blame, and new `graphics_plasma_problem` and `post_change_regression`
    troubleshooting profiles (16 UI symptoms / 17 closed profiles).
- **Security, Performance & Swedish (`sv`) Localization:**
  - Enforced AST `direct-pkexec` boundary checks, hardened Action Center plan
    pinning/interrupted-run observation and `0700` audit fallbacks, `LC_ALL=C`-hardened
    probes, cached `get_platform_profile()` and maintenance reads, guarded
    suspended NVIDIA dGPUs, and parallelized tweak snapshots.
  - Unlocked `I18nManager` + `QTranslator` in **Settings** (`en`, `sv`,
    `system`) and shipped compiled Swedish (`sv.qm`) translations alongside the
    English source catalog.

## Installation

### Fedora COPR (`fedora-44-x86_64` and `fedora-45-x86_64`)

```bash
sudo dnf copr enable loofitheboss/loofi-fedora-tweaks
sudo dnf install loofi-fedora-tweaks
```

### Direct RPM from GitHub Releases

Download `loofi-fedora-tweaks-37.1.0-1.*.noarch.rpm` along with `SHA256SUMS.txt`
from this release, verify the checksum, and install:

```bash
sha256sum -c SHA256SUMS.txt --ignore-missing
sudo dnf install ./loofi-fedora-tweaks-37.1.0-1.*.noarch.rpm
```
