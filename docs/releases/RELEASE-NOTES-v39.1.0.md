# Loofi Fedora Tweaks 39.1.0 “Harmony”

Harmony targets Fedora 45 and KDE Plasma 6.

## Install on Fedora

On a DNF-based system, enable the COPR repository and install the package.

```bash
sudo dnf copr enable loofitheboss/loofi-fedora-tweaks
sudo dnf install loofi-fedora-tweaks
```

If already installed from COPR, run `sudo dnf upgrade --refresh loofi-fedora-tweaks`.
See [Getting started](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/v39.1.0/docs/BEGINNER_QUICK_GUIDE.md) for a walkthrough.

## Start with Overview

[Overview](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/v39.1.0/docs/images/control-center/overview-dark-1280x800.png) shows compact live
measurements, suggested next steps and quick actions. Expand the details to
see measurement sources. Health shares the sampler and can compare repeated
periods of similar load and power conditions. The app keeps completed summaries
locally for up to 30 days while it runs. It adds no background service.

Press **Ctrl+K** and try “open folders with one click”, “reverse touchpad
scrolling” or “why is my battery draining?”. Search only opens the destination.
Choose a personal setting to apply it and check the verified value in place.
A saved value and its effect in the running session can differ. The Loofi
standard and your recorded previous value are separate choices.

## Bring a Blueprint to another computer

Read this computer or import a portable setup in
[Blueprint](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/v39.1.0/docs/images/control-center/setup-dark-1280x800.png). Review compatible
items and conflicts, save a named variant, and compare its revisions. Restoring
a past revision adds a new entry to the local history. Review the changes
separately before applying them. An interrupted review must still match its
configuration, current revision and active reference.

## Review software and changes

Apps builds long lists in batches. Searching covers the catalog and **Show
selected** keeps choices from other filters. Updates separates current sources
from stale, incomplete and unavailable checks. Scoped Flatpak results stay
in their detail view. Activity shows the time, recorded outcome and recovery
guidance with technical facts available on demand.

## Verified

- Local checks on Fedora 45 included 870 tests in the candidate selection,
  architecture, catalog, translation inventory, version consistency, Flake8,
  mypy with the CI PyQt6 stubs, and isolated wheel and source packaging.
- The Qt offscreen renderer exercised 234 combinations of routes, themes and
  sizes with fixture data. The shell check includes Health sampler ownership.
- Built and upgraded the local RPM in an isolated Fedora 45 container. The
  installed files passed `rpm -V`. A regular user ran the CLI and JSON smoke
  checks and started and closed the GUI with Overview visible offscreen.
- See the [verification report](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/v39.1.0/docs/reports/HARMONY-39.1.0.md) for measurements,
  artifact identity and test boundaries.

## Not tested

No live Plasma Wayland or GNOME session, physical sensors, screen reader,
battery discharge cycle, actual privileged change, native Polkit prompt,
offline update, firmware flash or reboot was exercised. The complete historical
test suite and VM matrix were not run.

## Known limitations

- The standalone GitHub RPM is unsigned. Use COPR for repository-signed
  packages. GitHub provides checksums and build attestations for the downloads.
- Hardware support depends on the local sensors. Short sessions, suspend,
  changes in power source and missing evidence can prevent a comparison.
  A deviation is a reason to investigate, not proof of cause.
- The local library remains limited to 50 distinct configurations and 1 MiB.
  Local revision history is separate from portable v1 and v2 documents.
  Older versions may reject the new local library schema after a variant is
  saved. Export a portable document before using an older release.
- English is the primary language. New text may fall back to English.
