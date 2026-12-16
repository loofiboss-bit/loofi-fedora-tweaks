# Verified Maintenance

The Loofi Fedora Tweaks v38.1.0 "Nexus" candidate retains one internal orchestrator as the
trust boundary for persistent system changes from both GUI and CLI. Apps,
Tweaks, Health, and Updates use the same controller while Activity & Recovery keeps
saved outcomes and follow-up state. Physical desktop validation remains separately documented.

## One approval for selected personal settings

A profile review groups eligible personal settings. Approving the checked
rows permits each matching change within the lifetime of that review.
Loofi prepares one action at a time and stops on drift, cancellation, failure
or an inconclusive verification. Cancellation lets the current operation
finish safely. Earlier successful changes stay in Activity.

After interruption, **Review unfinished plan…** reads current values and
requests a new selection and approval. A stored plan can never authorize
execution. Source changes, app transactions, system settings and repairs
keep their own reviews and any required desktop authentication.

For an update that needs a restart, open the relevant Activity record.
A later successful transaction cannot verify an earlier update. Follow the
record's verification instructions after reboot.

## The lifecycle

Open the task's owning page and review its selection or source. Catalog
browsing, search, and details are inert. A plan is created only after a fresh
preflight; sensitive actions add one concrete confirmation.

Every review shows five facts:

1. **Change** — the exact intended operation and affected resources;
2. **Risk** — impact and scope;
3. **Authorization** — why the desktop may request administrator approval;
4. **Verify** — the independent state check that follows execution; and
5. **Recovery** — rollback or the precise manual limitation.

The lifecycle is:

```text
preflight → review → explicit authorization → bounded run → independent verify
```

Plans expire and are re-preflighted immediately before execution. One
cross-process mutation lease prevents concurrent host changes. A process exit
code alone is never presented as verified success. Interrupted, failed, and
restart-required runs remain visible and require an explicit follow-up.

## Capability-aware actions

For the v34.0.1 candidate, Flatpak updates carry installation, full ref, origin,
before commit, and expected commit through the complete review and verification
path. Required dependencies are resolved and displayed before approval. A
changed operation set needs a new review. Readback covers every approved app
and dependency in its own installation, even after partial failure. Old runs
remain readable but unscoped evidence cannot establish verified success.
See [Flatpak updates](FLATPAK_UPDATES.md) for the exact workflow and CLI.

An action is available only when its platform capability, risk, authorization,
verification, and recovery contract are known. Traditional Fedora, Atomic
Fedora, and bootc deployments have different package and restart semantics.
Unknown detection fails closed.

Supported source-specific maintenance can include:

- system package updates;
- Flatpak updates when the command and remote are available;
- firmware status and update handoff;
- bounded package-cache cleanup;
- selected service or firewall changes with an exact verifier; and
- recovery-point creation or supported rollback guidance.

The Install catalog prefers Flatpak for ordinary GUI applications and Fedora
RPM for trusted system-integrated or command-line tools. Atomic Fedora RPM
layering remains unavailable until Loofi can verify package availability using
a supported rpm-ostree query. Loofi itself is distributed as an RPM and never
silently adds a remote.

Traditional Fedora package updates are staged as DNF5 offline transactions.
After the prepared result appears in Activity, a separate Action Center review
offers the exact command `dnf5 offline reboot`. Applying that reviewed action
requests authorization and restarts immediately; denying or cancelling
authorization leaves the original update pending. After restart, use Check
result on the original run to verify matching package changes in DNF5 history.

## CLI

```bash
loofi-fedora-tweaks --cli activity list
loofi-fedora-tweaks --cli activity show EVENT_ID
loofi-fedora-tweaks --cli changes apply PLAN_ID --yes
loofi-fedora-tweaks --cli changes verify RUN_ID
```

Use `--json` before the command for machine-readable output. `changes` is the
v29 compatibility spelling for Activity list/detail and explicit completion of
older saved plans. The CLI has no arbitrary shell or remote execution mode.
For a pending offline update, first create a review-only plan with
changes apply activate-fedora-offline-update --param source_run_id=RUN_ID
--dry-run, inspect its exact `dnf5 offline reboot` vector, and then apply the
plan with --yes --accept-no-rollback. After restart, verify the original
update-fedora-system run ID.

## What never happens automatically

Loofi does not perform unattended schedules, fix-all operations, automatic
restart, retry, rollback, or resume. A manual-only or unavailable action is
shown with its reason and safe alternative. Cancelling authorization leaves the
plan unexecuted.

## Evidence and support

Action verification and System Check resolution are separate facts. A linked
run waiting for restart remains pending until the new deployment is explicitly
verified and a later compatible check confirms the relevant state.

Support bundles contain bounded, redacted diagnostic evidence. They do not
contain secrets, raw process output, arbitrary command vectors, or executable
repair instructions. Review any archive before sharing it.
