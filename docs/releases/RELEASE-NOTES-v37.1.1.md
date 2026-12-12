# Loofi Fedora Tweaks 37.1.1 “Nexus”

Loofi Fedora Tweaks **37.1.1 "Nexus"** is a patch release that fixes COPR
publishing. The 37.1.0 GitHub release shipped normally, but its COPR build
submission failed on a `copr-cli` option-order error, so Nexus never reached
COPR users. 37.1.1 carries the corrected workflow and is the first Nexus
build delivered through COPR. There are no application changes.

## Changes

- **COPR publishing fix:** corrected the `copr-cli` build option order in
  the release workflows (`auto-release.yml`, `copr-publish.yml`).
- **CI maintenance:** bumped `actions/checkout` from 6.1.0 to 7.0.1.

## Installation

### Fedora COPR (`fedora-44-x86_64` and `fedora-45-x86_64`)

```bash
sudo dnf copr enable loofitheboss/loofi-fedora-tweaks
sudo dnf install loofi-fedora-tweaks
```

### Direct RPM from GitHub Releases

Download `loofi-fedora-tweaks-37.1.1-1.*.noarch.rpm` along with `SHA256SUMS.txt`
from this release, verify the checksum, and install:

```bash
sha256sum -c SHA256SUMS.txt --ignore-missing
sudo dnf install ./loofi-fedora-tweaks-37.1.1-1.*.noarch.rpm
```
