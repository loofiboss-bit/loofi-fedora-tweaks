# Testing & Quality Assurance — v37.1.0 "Nexus"

Loofi Fedora Tweaks uses automated quality gates to protect system safety and
prevent regressions before code is merged or published. Physical and manual
checks are supplementary evidence and never block publication; their status is
recorded as verified, pending, or unverified.

---

## 1. Automated Test Suite Metrics (v37.1.0)

- **Test Suite Results**: **5,766 passed, 33 skipped** (`0` failures) after dead-code consolidation and Blueprint 2.0 / System Insights / Fedora 45 regression additions.
- **Code Coverage**: **85.15%** line coverage (blocking CI gate is 85%).
- **Automated Validation**: Static typing (`mypy`), linting (`flake8`), architecture & `direct-pkexec` boundary checks (`validate_architecture.py`, `check_stabilization_rules.py`), packaging manifest verification, translation bundle check (`build_translations.py --check`), `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` 24-case accessibility matrix, and isolated Fedora 45 `rpmbuild -ba` all pass cleanly.
- **Evidence Boundaries**: Headless/offscreen tests prove logic, command construction, scroll ownership, and catalog contracts. Live QEMU/libvirt Fedora 44/45 VM execution (`python3 -m e2e.vm preflight --fedora-release 45` / `test-full`) and physical desktop checks remain separate manual evidence; see [publication evidence](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/reports/V37.1.0_RELEASE_PUBLICATION.md).

---

## 2. Running Tests Locally

Run the test suite using `just`:

```bash
# Run complete test suite with headless offscreen display
LOOFI_IPC_MODE=disabled QT_QPA_PLATFORM=offscreen just test

# Run a specific test file
just test-file test_product_catalog_records

# Run tests with code coverage check
LOOFI_IPC_MODE=disabled QT_QPA_PLATFORM=offscreen just test-coverage
```

---

## 3. Code Style & Static Analysis

```bash
# Run Flake8 linter
just lint

# Run Mypy static type checker
just typecheck

# Comprehensive multi-step verification gate
LOOFI_IPC_MODE=disabled QT_QPA_PLATFORM=offscreen just verify
```

---

## 4. Release Documentation & Packaging Checks

The release pipeline executes dedicated checks to prevent documentation drift:

```bash
# Verify release documentation, link targets, and version sync
python3 scripts/bump_version.py --check
python3 scripts/gen_tweaks_doc.py --check

# Verify canonical documentation-to-wiki mirrors
python3 scripts/sync_wiki_docs.py --check

# Validate RPM packaging metadata and AppStream XML
just check-packaging
```

## v33.0.1 VM qualification exception

The exact-version GUI candidate failed runs 38178492268 (AT-SPI timeout) and
38178492259 (guest Python/Qt6Gui crash). The maintainer authorized completing
publication without further VM investigation. Manual release run 38183736156
passed every other gate with VM E2E explicitly skipped. The crash remains
unresolved; earlier candidate VM passes do not qualify the exact release GUI.
