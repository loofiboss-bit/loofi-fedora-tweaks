# Verification and release

Run `just verify` for a working diff. CI uses the same safety and regression
selector with the event base. Candidate preparation runs all maintained
areas, architecture and catalog checks, then tests the built RPM as an
unprivileged user. Coverage reports and native VM runs are optional.

Follow the [release checklist](../../docs/RELEASE_CHECKLIST.md) for version
selection, package evidence, explicit authorization and publication checks.
