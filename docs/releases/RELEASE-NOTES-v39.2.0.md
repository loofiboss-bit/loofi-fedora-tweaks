# Loofi Fedora Tweaks 39.2.0 “Harmony”

Focused UI/UX polish, border and scaling refinement, bug fixes, stability
hardening, and Swedish translation updates for Fedora 45 and KDE Plasma 6.

## Highlights

### Crisp controls, unified borders, and 100–200% scaling

- Fixed text colliding with the dropdown chevron on the header `Guide:` menu
  button (`QToolButton#resumeGuideButton`) by adding dedicated
  `QToolButton::menu-button` styling, reserved right padding, and font-metric
  text elision with full tooltips/accessible names.
- Unified card/surface outlines (`surface_outline`) vs interactive control
  borders (`border`), added a subtle sidebar separator edge, styled `QComboBox`
  popup lists, `QCheckBox`/`QRadioButton` indicators, and Tweaks
  `Settings`/`Profiles` active toggles, and deduplicated conflicting rules in
  `assets/base.qss`.
- Replaced rigid `setFixedSize(...)` dimensions in `NotificationToast`,
  `NotificationPanel`, `DependencyDoctor`, and `FingerprintDialog` with
  font-metric-aware resizable layouts and plain-text notification rendering.

### Clearer everyday Overview and cross-page UX

- Replaced internal status strings and action slugs in Overview and Insights
  with human-readable text (`System: check required · Flatpak: check required`,
  resolved catalog titles such as `Window translucency` instead of
  `set-kde-translucency`, and `KDE Plasma` instead of `kde`).
- Aligned `Overview` and `Blueprint` horizontal margins with `PageHeader`,
  added hairline dividers between `Next steps` rows and `Maintenance` columns,
  left-aligned Maintenance links, refined `Quick actions` cards, placed the
  `Everyday guides` selector alongside `Open next step` in a responsive row,
  and expanded `Health` symptom cards to 3 columns on wide windows.

### Regression guards, bug fixes, hygiene, and Swedish localization

- Fixed a crash in **Security** (`SecurityTab.log()` calling `.append()` on a
  `QPlainTextEdit` from `DetailsDisclosure`) that affected Firewall, Privacy,
  USB Guard, and Sandbox actions, and added inline Firewall status feedback
  directly beneath the Firewall action buttons.
- Upgraded `scripts/capture_control_center_screenshots.py` to measure
  `QToolButton` `SC_ToolButton` vs `SC_ToolButtonMenu` subcontrol geometry
  against long guide titles (`maintain-your-system`) across 100%, 150%, 200%
  scaling and enlarged text.
- Removed obsolete `light.qss.bak` / `modern.qss.bak` backup stylesheets and
  updated `tests/test_commands.py` to patch `services.security.AuditLogger`
  directly (zero deprecation warnings).
- Expanded Swedish translations (`sv.ts`) across Overview, Everyday guides,
  Hardware strip, Notifications, and Fingerprint enrollment and recompiled
  `sv.qm`.

## Not tested

No live system mutations, Polkit authorization prompts, offline updates,
firmware flashes, suspend/resume cycles, or full QEMU VM reboot runs were
executed for this local release candidate.
