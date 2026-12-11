# Loofi Fedora Tweaks Wiki — v37.1.0 "Nexus"

Loofi Fedora Tweaks brings application management, desktop settings, **Blueprint
(My Fedora configuration)**, local System Insights, symptom diagnostics, and
verified operation history together — prioritizing **KDE Plasma 6** on
**Fedora 45** (with full Fedora 44 compatibility) and DNF5 while preserving
capability-aware support for GNOME, Fedora Atomic (`rpm-ostree`), and `bootc`.

**Current Release:** [v37.1.0 Nexus](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v37.1.0) (published 2026-12-11).
View explainable local System Insights on Overview and `--cli insights`, manage
versioned `loofi.setup/v1` and `v2` blueprints with saved diffs and drift
attribution from the primary **Blueprint** destination, inspect 84 declarative
controls, troubleshoot 16 symptoms with non-causal subsystem correlation and
1-click **System Check & Trends** access, and switch between English and
compiled Swedish (`sv.qm`) translations in Settings.

See [v37.1.0 release notes](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/releases/RELEASE-NOTES-v37.1.0.md)
and [publication evidence](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/reports/V37.1.0_RELEASE_PUBLICATION.md).
Publication is verified on GitHub and Fedora COPR ([build 11476727](https://copr.fedorainfracloud.org/coprs/loofitheboss/loofi-fedora-tweaks/build/11476727/) for
`fedora-44-x86_64` and `fedora-45-x86_64`).

**Previous releases:** [v36.2.0 Blueprint](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v36.2.0), [v36.1.0 Blueprint](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v36.1.0), [v35.0.0 Everyday](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v35.0.0), and [v33.0.1 Concord](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v33.0.1).

![Loofi Fedora Tweaks Overview](images/overview.png)

## Product principles

1. Browsing, search, and diagnosis do not modify the host.
2. Every persistent mutation uses the internal orchestrator with fresh
   preflight, bounded execution, and independent verification.
3. Traditional Fedora, Atomic, bootc, and unknown backends remain distinct;
   unsupported mutations fail closed.
4. There is no background daemon, web API, arbitrary shell execution,
   automatic retry, rollback, or reboot.
5. Physical environment claims require physical evidence; unrun environments
   remain `unverified`.

Physical GNOME, KDE, Atomic, Polkit, keyboard, Orca, and scaling checks remain
unverified; automated qualification is recorded in the release notes.

## The seven everyday destinations

| Destination | Purpose |
| --- | --- |
| **[Overview](GUI-Tabs-Reference#overview)** | Explainable System Insights, CPU, memory, GPU, storage, recorded state and guides |
| **[Tweaks](GUI-Tabs-Reference#tweaks)** | Settings and Profiles, scope, review, verification and restore |
| **[Apps](GUI-Tabs-Reference#apps)** | Catalog, Installed, Sources and exact selected-app review |
| **[Updates](GUI-Tabs-Reference#updates)** | Independent System, Flatpak and Firmware operations |
| **[Health](GUI-Tabs-Reference#health)** | Symptom diagnostics (16 symptoms), System Check & Trends, and reviewed recovery |
| **[Blueprint](GUI-Tabs-Reference#blueprint)** | Portable `loofi.setup/v1` & `v2` configurations, saved diffs, drift tracking, and selective restore |
| **[Activity](GUI-Tabs-Reference#activity)** | Recorded outcomes and eligible restoration |

Tools contains advanced destinations; Settings stays in the sidebar footer.

## Documentation

- **[Getting Started](Getting-Started)** — installation and first workflows
- **[GUI Reference](GUI-Tabs-Reference)** — the seven everyday destinations and Tools
- **[CLI Reference](CLI-Reference)** — bounded read-first CLI commands
- **[Atomic Fedora](Atomic-Fedora-Support)** — immutable deployment behavior
- **[Troubleshooting](Troubleshooting)** — diagnostic and recovery runbooks
- **[Configuration](Configuration)** — XDG state and privacy boundaries
- **[Security Model](Security-Model)** — authorization and execution boundary
- **[Testing](Testing)** — automated and physical qualification rules
- **[Screenshots](Screenshots)** — current interface gallery
- **[Changelog](Changelog)** — release history

## Install

```bash
pkexec dnf copr enable loofitheboss/loofi-fedora-tweaks
pkexec dnf install loofi-fedora-tweaks
loofi-fedora-tweaks
```

Source code and releases are available in the
[GitHub repository](https://github.com/loofiboss-bit/loofi-fedora-tweaks).
Packages are published in the
[Fedora COPR project](https://copr.fedorainfracloud.org/coprs/loofitheboss/loofi-fedora-tweaks/).
