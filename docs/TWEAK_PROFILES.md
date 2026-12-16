# Portable tweak profiles

Use **Tweaks → Profiles → Save profile…** to read and select supported user settings.
Use **Load profile…** to review current and desired values, select changes, and
explicitly approve their application. Profiles transfer between supported Fedora
GNOME desktops or between supported Fedora KDE Plasma desktops. System-wide
settings, unavailable settings, and custom values outside the current choices
are omitted from export with an explanation.

## File format

Profiles are user-selected UTF-8 JSON files, limited to 64 KiB and 128 settings.
The format is closed: duplicate keys or identifiers, extra fields, malformed
values, and unknown schema versions are rejected. Unknown setting identifiers
remain visible in the import review but cannot be applied.

```json
{
  "schema": "loofi.tweak-profile/v1",
  "name": "My GNOME settings",
  "desktop": "gnome",
  "settings": [
    {"id": "gnome-mouse-left-handed", "value": "true"},
    {"id": "gnome-keyboard-repeat", "value": "false"}
  ]
}
```

After a profile is applied, its per-setting result remains inline in Tweaks;
the Activity link opens the exact recorded run. A read-only recheck starts
without waiting for a result dialog to be dismissed.

Values use the stable setting identifiers and string literals in the
[Tweak catalog](TWEAKS.md). Export includes only current supported choices.
Profiles contain no commands, credentials, or restoration history.

## Edit personal profiles

Open **Tweaks → My profile library → Edit a copy…** to use a built-in or personal
profile as a starting point. Edit the name, inclusion boxes and target values
using the same controls as the tweak catalog. Installed dynamic choices are
read independently before editing. Unknown or unavailable original settings
remain included with their exact values; clear their boxes to remove them.
Original custom targets can also be retained without coercion.

**Save new version** writes only to the local profile library and keeps the
original profile. Change the name or settings to create a new content identity;
identical content is deduplicated by the library. Saving never applies settings.
Open the saved entry and choose **Review selected profile…** for a fresh review
with the existing drift checks, sequential application and verification.
Validation and file write failures are shown without changing computer settings.
The portable v1 format and restoration history remain unchanged.

## CLI

```bash
loofi-fedora-tweaks --cli tweaks profile export settings.json --name 'My settings'
loofi-fedora-tweaks --cli tweaks profile export input.json --ids gnome-mouse-left-handed gnome-keyboard-repeat
loofi-fedora-tweaks --cli tweaks profile preview settings.json --json
loofi-fedora-tweaks --cli tweaks profile apply settings.json
loofi-fedora-tweaks --cli tweaks profile apply settings.json --yes
loofi-fedora-tweaks --cli tweaks profile library add settings.json
```

Without `--yes`, apply prints a fresh review and does not change settings.
With `--yes`, apply creates and confirms a fresh local review; it does not reuse
a previous CLI preview. Optional `--ids` limits apply to available changed rows.
JSON review and result output use the same domain data as the GUI.

## Verification and recovery

The immutable local review expires after 30 minutes. Only one Action Center
plan is prepared at a time, immediately before its selected change. The
current value, requested value, action metadata, and exact command must still
match the approved review. The existing controller revalidates again at
confirmation. Identical values are skipped.

Each change is independently read back before the next begins. Drift,
cancellation, execution failure, or failed verification stops remaining
changes. Completed changes remain recorded in **Activity**, and **Restore
previous value** uses that local verified history. KDE window settings also
verify application in the active Plasma session; a failure there preserves
the verified saved setting and stops remaining changes with a clear message.
Cancellation waits for the current operation and verification to finish.

## Review an unfinished selection

The v38.1.0 candidate saves an approved selection locally before changing
the first setting. From **Tweaks → Profiles**, choose the plan and select
**Review unfinished plan…** to read current values again. A previous
approval cannot be reused.

- **Verified earlier** means Activity confirms the former result. To change it again, start a separate review.
- **Earlier result unavailable** means the earlier success could not be confirmed from retained history. Check Activity before starting a new change.
- **Already matches** needs no action. The current value alone cannot establish that Loofi set it.
- **Ready to change** is eligible for a new approval. Untick it to defer that row.
- **Cannot verify** and **Unsupported target** are unavailable for this review.

Cancel to keep the selection, or use **Forget plan…** to remove it from the
active list. See [state integrity](STATE_INTEGRITY.md) for storage details.

## KDE appearance entries

Profiles can include `kde-cursor-theme`, `kde-cursor-size` and
`kde-plasma-style` without changing the portable format. Themes must be
installed on the destination. Pointer controls require KDE Wayland; theme and
size can appear in either order and preserve each other's current saved value.
After each verified pointer write Loofi sends a separately recorded notification.
Notification failure stops remaining profile changes, while the original saved
change remains verified and available for eligible restoration in Activity.
Notification success does not qualify visual effect in the running desktop.
