<p align="center">
  <img src="docs/images/readme-banner.svg" alt="Loofi Fedora Tweaks — v37.1.0 Nexus" width="100%"/>
</p>

<p align="center">
  <a href="https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v37.1.0"><img src="https://img.shields.io/badge/Release-v37.1.0_Nexus-6B5CE7?style=for-the-badge&logo=github" alt="Release v37.1.0 Nexus"/></a>
  <a href="https://github.com/loofiboss-bit/loofi-fedora-tweaks/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/loofiboss-bit/loofi-fedora-tweaks/ci.yml?branch=master&style=for-the-badge&logo=githubactions&label=CI" alt="CI"/></a>
  <a href="https://copr.fedorainfracloud.org/coprs/loofitheboss/loofi-fedora-tweaks/"><img src="https://img.shields.io/badge/COPR-Fedora_44_%26_45-3C6DF0?style=for-the-badge&logo=fedora&logoColor=white" alt="COPR Fedora 44 and 45"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-2EA043?style=for-the-badge" alt="MIT License"/></a>
</p>

<p align="center">
  <a href="#install">Install</a> •
  <a href="#what-it-does">What it does</a> •
  <a href="#my-fedora-configuration">My Fedora configuration</a> •
  <a href="#command-line">CLI</a> •
  <a href="#safety">Safety</a> •
  <a href="#documentation">Documentation</a>
</p>

<p align="center">
  <img src="docs/images/control-center/overview-dark-1280x800.png" alt="Loofi Fedora Tweaks — Overview" width="900"/>
</p>

## What it does

Loofi Fedora Tweaks is a native PyQt6 control center and read-first CLI for
Fedora Linux, prioritizing **KDE Plasma 6** on **Fedora 44 and Fedora 45** while
preserving capability-aware support for **GNOME**, **Fedora Atomic**
(`rpm-ostree`), and **bootc** systems.

Start on **Overview** for a task-oriented summary of relevant next steps,
recorded maintenance, optional guides, **My Fedora configuration**, and a
collapsible live hardware monitor.

| Destination | Purpose |
| --- | --- |
| **Overview** | Explainable local System Insights, recent maintenance status, guides, and collapsible live CPU, RAM, GPU, storage, network, temperature, and battery readings. Unavailable metrics explain why. |
| **Tweaks** | Browse and search **84** declarative controls (46 GNOME, 36 KDE Plasma, 2 shared), compare current vs target values, review built-in or personal profiles, apply with independent readback, and restore verified previous values. |
| **Apps** | Search local AppStream RPM catalogs and Flatpak remotes, inspect Flatpak metadata permissions, compare installations, review dependencies cleanly, and remove exact packages/refs safely. |
| **Updates** | Check and update System packages, Flatpaks, and Firmware in separate reviewed transactions, inspect upgrade readiness, and verify reboot outcomes. |
| **Health** | Start from 16 user symptoms, run bounded read-only diagnostics with non-causal subsystem correlation, open **System Check & Trends** in one click, and apply one reviewed fix without blanket automation. |
| **Blueprint** | Save, version, diff, and track drift against portable `loofi.setup/v1` and `loofi.setup/v2` personal Fedora configurations with external-change attribution and selective restore planning. |
| **Activity** | Track completed, interrupted, or reboot-pending runs with inline recovery banners, before/after verification evidence, and eligible restoration actions. |

Expand **Tools** in the sidebar footer group for **System**, **Storage**,
**Network**, **Security**, and **Logs**, or press `Ctrl+K` anywhere to jump to a
setting, profile, guide, or symptom without changing system state.

## What's new in v37.1.0 "Nexus"

The **[v37.1.0 Nexus](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v37.1.0)** release
(2026-12-11, targeting Fedora 44 and Fedora 45 across KDE Plasma 6) builds on `v36.2.0 Blueprint`, `v36.1.0 Blueprint`, `v35.0.0 Everyday`, and `v33.0.1 Concord`:

- **Fedora 45 default & unified architecture:** Promoted `FedoraReleasePolicy.fedora45_qualified()` as runtime default (`44`/`45` supported, `46-preview` preview), fixed `MaintenanceTrendAnalyzer` incomplete/cross-producer false resolution, introduced a unified Qt-free `SystemContextService`, and deleted dead legacy UI/diagnostic modules.
- **Local deterministic System Insights:** Added `InsightsEngine` (`core/insights/`) and `loofi-fedora-tweaks --cli insights [--json]` surfacing explainable, evidence-backed recommendations on **Overview** without external AI or background daemons.
- **Blueprint 2.0 (Configuration Intelligence):** Promoted **Blueprint** to a primary Everyday sidebar destination (7 items), preserved 100% `loofi.setup/v1` compatibility while adding opt-in `loofi.setup/v2`, local library v2 lineage & active drift references, side-by-side diffs, external-change drift attribution, RPM-vs-Flatpak conflict detection, selective restore planning, and `setup diff|drift|history|export` CLI commands.
- **Fedora 45 / KDE Plasma 6 & Smart Troubleshooting:** Updated KWin scripting to Plasma 6 APIs, added `plasma-login-manager` and F45 DNF5 repo path support, fixed `kscreen-doctor --json`, hybrid GPU sysfs detection, NVMe/Btrfs probes, added subsystem-matched non-causal correlation and `graphics_plasma_problem` / `post_change_regression` profiles, and added 1-click **System Check & Trends** access from **Health**.
- **Security, performance & Swedish (`sv`) localization:** Enforced AST `direct-pkexec` boundary checks, `LC_ALL=C`-hardened probes, platform/maintenance caching, suspended NVIDIA dGPU guards, parallelized tweak snapshots, and unlocked `I18nManager` + `QTranslator` in **Settings** with compiled Swedish (`sv.qm`) translations.

See the [v37.1.0 release notes](docs/releases/RELEASE-NOTES-v37.1.0.md),
[publication evidence](docs/reports/V37.1.0_RELEASE_PUBLICATION.md), and
[product definition](docs/PRODUCT.md) for full details and evidence boundaries.

### My Fedora configuration

**My Fedora configuration** lets you save named sets of installed RPM/Flatpak
applications and supported desktop settings as portable data-only
`loofi.setup/v1` JSON:

- **Read & export:** Snapshot selected apps and settings into your private local library or export data-only JSON (never commands, credentials, home files, or prior approvals).
- **Preview & compare:** Inspect every item before import, compare against fresh system observations with a side-by-side diff card, and choose target Flatpak installations or local repositories explicitly.
- **Reviewed execution & restart recovery:** Apply sources, applications, and desktop settings sequentially through existing Action Center reviews. Already-satisfied items and unrelated apps are left untouched; interrupted runs prompt a fresh comparison on restart.
- **CLI inspection:** `setup list`, `setup show SETUP_ID`, `setup compare SETUP_ID`, `setup diff LEFT_ID RIGHT_ID`, `setup drift [SETUP_ID]`, `setup history SETUP_ID`, and `setup export SETUP_ID OUTPUT` (with `--json`).

## Install

### Fedora COPR (`fedora-44-x86_64` and `fedora-45-x86_64`)

```bash
sudo dnf copr enable loofitheboss/loofi-fedora-tweaks
sudo dnf install loofi-fedora-tweaks
```

Launch **Loofi Fedora Tweaks** from your desktop menu or run `loofi-fedora-tweaks`.
Administrator authorization is requested through Polkit only when an explicit
system change requires it. Never run the GUI as `root`.

### Run from source

```bash
git clone https://github.com/loofiboss-bit/loofi-fedora-tweaks.git
cd loofi-fedora-tweaks
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e '.[dev]'
PYTHONPATH=loofi-fedora-tweaks python3 loofi-fedora-tweaks/main.py
```

## Command line

```bash
loofi-fedora-tweaks --cli info
loofi-fedora-tweaks --cli check
loofi-fedora-tweaks --cli insights --json
loofi-fedora-tweaks --cli tweaks list
loofi-fedora-tweaks --cli tweaks preset preview reduced-motion
loofi-fedora-tweaks --cli tweaks preset apply file-navigation --yes
loofi-fedora-tweaks --cli tweaks profile library compare focus privacy-basics
loofi-fedora-tweaks --cli apps list
loofi-fedora-tweaks --cli apps installed
loofi-fedora-tweaks --cli apps details app/org.mozilla.firefox/x86_64/stable --installation user
loofi-fedora-tweaks --cli updates check
loofi-fedora-tweaks --cli updates sources
loofi-fedora-tweaks --cli updates flatpaks --installation user
loofi-fedora-tweaks --cli updates prepare-upgrade --target 44
loofi-fedora-tweaks --cli updates restart-advice
loofi-fedora-tweaks --cli setup list
loofi-fedora-tweaks --cli setup compare SETUP_ID
loofi-fedora-tweaks --cli setup drift
loofi-fedora-tweaks --cli setup diff LEFT_ID RIGHT_ID
loofi-fedora-tweaks --cli guides list
loofi-fedora-tweaks --cli activity list
loofi-fedora-tweaks --cli doctor
loofi-fedora-tweaks --cli support-bundle
```

Pass `--json` before the subcommand for machine-readable output.

## Safety

- **No arbitrary commands or shell:** Every action uses typed schemas and explicit argument vectors (`shell=False`) with bounded timeouts.
- **Standard Polkit escalation:** Privileged changes request authorization per transaction via `pkexec`; there is no background daemon, local web API, or persistent sudoers rule.
- **Independent verification & recovery:** Exit code `0` alone is never treated as success; probes verify the resulting host state and support verified value restoration where available.
- **No hidden automation:** Loofi never reboots, retries failed mutations, or modifies repositories unattended.

## Development

```bash
just test               # run test suite
just lint               # flake8
just typecheck          # mypy
just verify             # full quality gate + architecture + >= 85% coverage
just check-packaging    # build & inspect wheel/sdist manifest
just build-rpm          # build local RPM
```

See [CONTRIBUTING](CONTRIBUTING.md), [ARCHITECTURE](ARCHITECTURE.md), and the
[design system](DESIGN.md).

## Documentation

[User guide](docs/USER_GUIDE.md) · [Getting started](docs/BEGINNER_QUICK_GUIDE.md) ·
[Tweaks catalog (84)](docs/TWEAKS.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) ·
[Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Security policy](SECURITY.md)

## License

MIT
