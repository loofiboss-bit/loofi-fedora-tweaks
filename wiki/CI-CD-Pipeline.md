# Verification and publication

| Workflow | Purpose |
| --- | --- |
| `ci.yml` | Select safety tests and affected regressions with the same runner as `just verify`. Check code quality, architecture, security and packaging. |
| `auto-release.yml` | Run maintained candidate checks, build packages and test the installed CLI and offscreen GUI before the publication steps. |
| `copr-publish.yml` | Submit an authorized build and check its Fedora targets. |
| `publish-wiki.yml` | Publish repository-owned wiki content. |

See [Testing](Testing) for the local workflow. There is no minimum test coverage
percentage or mandatory VM run. Native checks can add evidence for desktop
interaction, package transactions and reboots.

A push to master or a version tag can trigger publication. Prepare candidates
locally until publication is authorized. Confirm the tag, release assets and
COPR build independently before describing a version as public.
