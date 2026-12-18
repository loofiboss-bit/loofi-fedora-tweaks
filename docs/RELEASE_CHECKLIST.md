# Release checklist

Use this checklist to prepare a version candidate and qualify its package.
The repository's `master` push and `v*` tag workflows can publish automatically,
so keep local verification separate from release authorization.

## 1. Choose a version

Check the active source version and inspect local and remote tags before
selecting the next version. Never reuse a tag that points to another commit
lineage. Select the next version and codename from the reviewed branch and
available tag history; do not copy an older candidate value.

```bash
python3 scripts/bump_version.py --check
git tag --list 'v*'
git ls-remote --tags origin
```

Run `scripts/bump_version.py` with the reviewed version and codename using
`--dry-run`. Review its proposed changes, then repeat the command without
`--dry-run` and run `--check` to confirm the active version sources agree.

The script checks and updates `loofi-fedora-tweaks/version.py`,
`loofi-fedora-tweaks.spec`, and `pyproject.toml`. It does not require retired
statistics or adapter tools and does not create workflow scaffolding.

## 2. Keep documentation current

- [ ] Add an accurate unreleased or dated release entry to `CHANGELOG.md`.
- [ ] Update `ROADMAP.md` to distinguish candidate, released, and deferred work.
- [ ] Regenerate `docs/TWEAKS.md` from the catalog.
- [ ] Update current documentation headings and describe what automated
  evidence covers and where its boundaries are.

```bash
python3 scripts/gen_tweaks_doc.py
python3 scripts/gen_tweaks_doc.py --check
```

## 3. Match checks to risk

- Use `just verify-list` and `just verify` for working changes. Set `TEST_BASE`
  to the merge base for branch work. CI uses the same selector. Unknown or
  shared code widens the selection. Safety cases always run.
- Run `just verify-release` for the maintained product areas, architecture
  boundaries, catalog and version. Check lint and types for code changes.
- Exercise denied authorization, invalid inputs, plan drift, interrupted writes,
  failed independent verification and safe restoration wherever applicable.
  A failing safety case blocks the affected change. Preserve system reviews.
- Use `just test`, `just test-coverage` or an isolated VM when the risk calls
  for broader evidence. No coverage percentage or VM matrix is required.
  A real reboot claim requires a real reboot of the tested package.

## 4. Check the candidate and record evidence

Run `just check-packaging` in a disposable source copy because it clears
`build/`. Run `just build-rpm` and record NEVRA, size and SHA-256. Install the
exact RPM in an isolated Fedora environment. As a temporary regular user run

```bash
python3 scripts/package_smoke.py --launcher /usr/bin/loofi-fedora-tweaks
timeout 30 python3 -I scripts/package_gui_smoke.py
```

Record **Verified**, **Not tested** and **Known limitations** in every
version's release notes. Identify the environment, commands, observed results,
failed checks, fixture boundaries and optional tests skipped. Separate CLI,
offscreen GUI, active desktop, physical hardware and publication evidence.
Run `git diff --check` and inspect the working tree before handoff.

## 5. Understand publication triggers

The CI workflow validates pull requests and pushes. The auto-release workflow
also runs on pushes to `master` and `v*` tags; when all release gates pass, it
can create the version tag and publish release artifacts, then publish to the
configured COPR project. Do not push a candidate to `master`, create a release
tag, or start a release workflow unless publication has been explicitly
authorized.

For an authorized release, verify the workflow's checks and independently read
back the tag, GitHub release assets, and COPR build/package before describing
the release as public. A green local build or an edited document is not
publication evidence.

## Local package installation

When local installation is explicitly in scope, inventory the installed RPM
and running application, back up app settings privately, and simulate the
exact package transaction. Install only after the simulation succeeds. Read
back NEVRA, package integrity, CLI behavior, settings checksum, and package
consistency. Preserve user settings and do not infer physical qualification
from generated screenshots.
