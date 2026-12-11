# Translation Bundles (`en` and `sv`)

Loofi Fedora Tweaks ships English (`en`) as its source language and Swedish (`sv`) as its first compiled translation bundle (`sv.qm`), covering the Everyday user workflow (`Overview`, `Tweaks`, `Apps`, `Updates`, `Health`, `Blueprint`, `Activity`, and `Settings`) with clean English fallback for deeper `Tools` surfaces.

## Building `.qm` Bundles

```bash
python3 scripts/build_translations.py
```

This invokes `lrelease-qt6` (or `lrelease`) to compile non-English `.ts` files into binary `.qm` bundles loaded by `utils/i18n.py` (`I18nManager.set_locale()`).

## Verification

- `python3 scripts/check_translation_inventory.py --check` validates `en.ts` locators.
- `tests/test_i18n.py` verifies `I18nManager` locale selection (`en`, `sv`, `system`), real `QTranslator` loading of `sv.qm`, placeholder parity, and unsupported-locale rejection.
