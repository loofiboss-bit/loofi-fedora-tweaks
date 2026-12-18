# Testing Harmony

Activate your development environment in the source checkout. Run `just verify`
to check command construction, authorization boundaries, transaction plans,
readback, interruption and recovery alongside regressions for changed paths.
`just verify-list` previews the selection. Set `TEST_BASE` to compare against
a branch base. The default compares working changes with HEAD.

For a candidate run `just verify-release`, lint and type checks, and follow the
[release checklist](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/RELEASE_CHECKLIST.md).
Package checks include the installed CLI, JSON responses and GUI startup as a
regular user. Offscreen checks use isolated data. Record physical desktop and
reboot results separately.

The complete suite (`just test`), coverage report (`just test-coverage`) and
Fedora VM runner (`just test-full`) are optional. Select them according to risk.
Record **Verified**, **Not tested** and **Known limitations** for each release.
Never treat a skipped check as a successful result.
