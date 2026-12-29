# Loofi Fedora Tweaks

The **39.2.0 Harmony** release delivers refined borders, crisp 100–200% HiDPI
scaling, human-readable Overview summaries, a Security activity log fix,
expanded Swedish (`sv`) translations, compact monitoring, local Health
comparisons, and portable Blueprints with local revision history. Fedora 45 and
KDE Plasma 6 are the primary target. See [Getting Started](Getting-Started) for
a walkthrough and [Testing](Testing) for the evidence policy.

Check [GitHub Releases](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases)
for published versions.

**Previous releases:** [v39.1.0 Harmony](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v39.1.0), [v38.1.0 Nexus](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v38.1.0), [v37.1.1 Nexus](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v37.1.1), [v36.2.0 Blueprint](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v36.2.0), and [v35.0.0 Everyday](https://github.com/loofiboss-bit/loofi-fedora-tweaks/releases/tag/v35.0.0).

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
