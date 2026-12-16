# Loofi Fedora Tweaks 38.1.0 “Nexus”

Nexus brings Smart Start, Blueprint comparisons and maintenance suggestions
together in Overview. Review personal settings as a group, keep control over
system changes and pick up an interrupted plan after a restart.

For Fedora 44 and 45, see the [installation and first-run guide](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/BEGINNER_QUICK_GUIDE.md).

## Three ways to start

### Set up your desktop

Choose a goal in **Overview → Smart Start**. Only supported presets appear.
**Review settings** shows the current and proposed values together. Deselect
any unwanted changes and approve the remaining personal settings once.
Loofi prepares and checks each change independently. A changed value,
cancellation or failed verification stops the remaining work.

### Compare with your Blueprint

Use **Review Blueprint** to open the saved reference behind a suggestion.
Inspect differences and choose **Review changed settings…** for a fresh
personal settings review. Loofi distinguishes Flatpak installations and
keeps incomplete inventory results uncertain. Sources, applications and
privileged operations retain their separate reviews. Existing portable
`loofi.setup/v1` and `loofi.setup/v2` documents remain supported.

### Investigate maintenance

Expand **Why this suggestion?** to see available observations and their
measurement time. Follow the suggestion to the relevant Activity record,
Flatpak installation, update or trend. A later successful operation cannot
verify a different run. Missing observations cannot resolve a finding.
Inspect the local report with `loofi-fedora-tweaks --cli --json insights`.

## After an interruption

Use **Overview → Open profiles** or **Tweaks → Profiles**. Choose the
unfinished plan and select **Review unfinished plan…**. Loofi checks current
values again and asks for fresh approval. Verified steps stay out of the
selection. An interrupted write that now matches the target requires no
further action, but the value alone cannot prove that Loofi changed it.

Cancel to keep the selection, defer individual rows by unchecking them or
choose **Forget plan…** to remove the reminder. Previously applied changes
remain in place. Check **Activity** for available recovery options. For a
Blueprint configuration, compare it again from **Blueprint**.

## Release checks

On 2026-12-16 the local candidate RPM passed fresh installation and upgrade from
37.1.1 in offline Fedora 44 and 45 containers. Its SHA-256 digest is
`f5ec7a3b57120e2493aa909de445dc7accddbd34cc012adde4be9526487d5e77`.
This identifies the tested file. Rebuilt packages have their own digests.

The same RPM passed 13 required checks before a Fedora 45 KDE Wayland guest
reboot and three after it. The tests verified guide and Dolphin state,
a fresh approval for an interrupted profile, and a signed offline test package
upgrade from 1.0 to 2.0. A separate check rejected a changed signing-key path after review.

**Offline reboot limitation.** DNF5 can return success when its reboot prompt
receives end-of-file, leaving the update staged. The guest harness explicitly
confirmed this prompt and checked the new boot ID and DNF history. If the
desktop stays open, check the pending transaction with `dnf5 offline status`.
Save your work before confirming `sudo dnf5 offline reboot` in a terminal.

To run the checks with a new build, use a dedicated guest and report directory.

```bash
just release-prep
python3 scripts/sync_wiki_docs.py --check
python3 -m e2e.vm preflight --fedora-release 45
python3 -m e2e.vm test-full --fedora-release 45 --desktop wayland --reboot-check
python3 -m e2e.release_evidence test-results/e2e
```

Keep the RPM, checksums, host summary, both guest results, JUnit reports
and offline update evidence together. Required tests must run successfully
before and after a real guest reboot. The verifier checks the candidate hash,
distinct boot IDs and independent package readback. A skipped required test,
a missing report or an offscreen-only test run cannot qualify the candidate.
Physical hardware, GNOME and screen-reader testing require separate evidence.

See the [user guide](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/USER_GUIDE.md), [profile recovery](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/TWEAK_PROFILES.md)
and [verification model](https://github.com/loofiboss-bit/loofi-fedora-tweaks/blob/master/docs/VERIFIED_MAINTENANCE.md).
