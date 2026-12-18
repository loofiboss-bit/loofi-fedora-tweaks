# Harmony 39.1.0 local verification

Candidate checked on 2026-12-17 and 2026-12-18. The baseline is
`08e43e1c5ce7e9fc18b97e0cd8138b52cbe7a34c`. The candidate is an uncommitted
working tree. The measurement harness identified the application source tree
as SHA-256 `10fed564138c02f2bdd281ab34801bd4d184b286fae1ee1df5ddfd8604a4fbda`.

## Verified

- `just verify-release` passed 870 tests in 11.63 s of pytest time. One existing
  deprecation warning mentioned `utils.audit`. Stabilization, architecture,
  catalog, translation inventory and version checks passed.
- A separate 105 tests passed for the wiki mirror, shell, older vertical
  workflows, navigation destinations, update diagnostics, installed application
  scope and Flatpak CLI. These runs are reported separately.
- `just lint`, `just typecheck`, `python3 scripts/sync_wiki_docs.py --check` and
  `git diff --check` passed. The system Qt stubs reported missing `pyqtSignal`
  arguments. The passing run used `LOOFI_TYPE_PYTHON` pointing to an isolated
  interpreter with PyQt6-stubs 20250824, matching the CI stub package.
- `just check-packaging` passed in a disposable copy with the candidate
  sources. `just build-rpm` produced the local Fedora 45 RPM below.
- `python scripts/capture_control_center_screenshots.py OUTPUT` rendered 234
  offscreen states with fixture data at 900×650, 1280×800 and 1600×900 in
  light, dark and high contrast. Geometry checks reported zero unexpected
  horizontal scroll ranges, clipped controls, clipped wrapped labels or table
  theme issues. The shell asserted that Health used the window's sampler.
  [Overview](../images/control-center/overview-dark-1280x800.png),
  [Health](../images/control-center/health-dark-1280x800.png) and
  [Blueprint](../images/control-center/setup-dark-1280x800.png) show example data.

### Workflow boundaries

| Flow | Evidence |
| --- | --- |
| Search, change and restore | The three fixed phrases reached the intended KDE setting or symptom. Separate widget tests exercised selection and restoration with injected results. One personal choice emitted the change request without a second approval. Tests exercised readback, failure and restoration with isolated state. |
| Transfer and adapt | Setup import and export, conflicts, chronological A → B → A, repeated-save deduplication, selective adaptation, restore-as-new and stale resume rejection passed with local fixtures. |
| Recommendation to Activity | Tests preserved the exact older run after later success, separate Flatpak scopes and stale source status. A scoped or partial check cannot replace a pending verification. |

For a simulated search-only diff the selector chose 14 files and 238 tests
(3.79 s). A shared action change selected 52 files and 867 tests (18.40 s).
Both included the invariant safety group. The working diff also included
changed tests. Times vary with concurrent workload.

### Performance

Fedora 45, Python 3.15.3, Qt and PyQt 6.12.1, offscreen. The baseline catalog
ran from a clean local clone. The candidate command was

```sh
python scripts/measure_ux_baseline.py --compare-ref HEAD --rows 500 \
  --catalog-sizes 500 --samples 30 --startup-pairs 5 \
  --rpm rpmbuild/RPMS/noarch/loofi-fedora-tweaks-39.1.0-1.fc45.noarch.rpm
```

| Measurement | Baseline | Harmony |
| --- | ---: | ---: |
| Imports through first Qt event pump, median of five processes | 620.93 ms | 567.10 ms |
| Shell constructor and first pump only, median | 188.96 ms | 217.68 ms |
| Resident memory after navigation, median | 98,548 KiB | 98,168 KiB |
| Warm Overview/Tweaks shell navigation, median / p95 of 80 | 26.37 / 46.45 ms | 25.97 / 45.27 ms |
| Construct synthetic 500-app catalog | 619.69 ms | 128.30 ms |
| Existing Overview/Apps pages, median / p95 of 30 | 22.45 / 77.01 ms | 6.09 / 18.12 ms |
| Catalog last key to filtered list, median / p95 of 30 | 38.08 / 45.24 ms | 12.44 / 31.40 ms |
| Global Search model, median / p95 of 30 | 0.27 / 0.39 ms | 0.33 / 0.82 ms |
| Correct first matches on three fixed phrases | 1 of 3 | 3 of 3 |

The phrases were “open folders with one click”, “reverse touchpad scrolling”
and “why is my battery draining?”. The earlier model missed the first and
third. Search timings exclude opening the dialog. The catalog renders 24
initial rows, with all items searchable. An earlier five-pair run before
deferring troubleshooting imports showed a 2.85% paired startup regression.
The final paired median improved by 8.67%, with one of five pairs slower.
Shell construction alone was slower. These timings do not establish cold
startup or native desktop latency.

A separate controller fixture switched consumers ten times at 100 ms intervals
with an injected collector in both versions. Calls dropped from 11 to 1,
process CPU time from 17.81 to 8.47 ms and final resident memory from 63,420
to 62,400 KiB. Both timers stopped with no additional calls over 2.2 seconds
of inactivity. This measures scheduling, not physical probe cost. The baseline
used the same consumer names synthetically. A separate delayed sensor test
checked that a slow reading could not block fast readings.

### Installed RPM

- `loofi-fedora-tweaks-1:39.1.0-1.fc45.noarch`, 1,045,263 bytes.
- SHA-256 `83f6d825147f31be00b777eef4a05298db001f5ceab59873a972c6c3f25f15fa`.
- Used a disposable, offline Fedora 45 container with the previous 37.1.1 RPM.
  The default signature check rejected the unsigned local build. The isolated
  upgrade used digest verification for that transaction only. The installed
  version matched and `rpm -V loofi-fedora-tweaks` reported no differences.
- As a regular container user, `python3 scripts/package_smoke.py --launcher /usr/bin/loofi-fedora-tweaks`
  passed the installed CLI, doctor and JSON contracts. The separate
  `timeout 30 python3 -I scripts/package_gui_smoke.py` opened Overview and
  exited normally. No host package or desktop setting was changed.

## Not tested

No real system mutations, Polkit interaction, suspend, reboot, firmware,
physical hardware, long battery run, live Plasma or GNOME session, screen
reader, Fedora 44 or Atomic installation, full historical suite, remote CI,
signed distribution or publication. The VM runner was not used.

## Known limitations

Fixture-based workflows validate distinct steps. They do not prove an
end-to-end physical change or the cause of an observed hardware deviation.
The short controller test cannot establish long-term memory behavior. A
real transfer between two machines and the one-month retention period were
simulated. The local library schema and size limits are documented in the
[candidate notes](../releases/RELEASE-NOTES-v39.1.0.md).
