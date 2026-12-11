#!/usr/bin/env python3
"""Compile Qt Linguist .ts translation files into binary .qm bundles."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRANSLATIONS_DIR = ROOT / "loofi-fedora-tweaks" / "resources" / "translations"


def find_lrelease() -> str | None:
    for tool in ("lrelease-qt6", "lrelease6", "lrelease"):
        path = shutil.which(tool)
        if path:
            return path
    return None


def main() -> int:
    lrelease = find_lrelease()
    if not lrelease:
        print("[build-translations] ERROR: lrelease-qt6 / lrelease not found.", file=sys.stderr)
        return 1
    ts_files = sorted(p for p in TRANSLATIONS_DIR.glob("*.ts") if p.stem != "en")
    if not ts_files:
        print("[build-translations] No non-English .ts files found.")
        return 0
    for ts_file in ts_files:
        qm_file = ts_file.with_suffix(".qm")
        result = subprocess.run(
            [lrelease, str(ts_file), "-qm", str(qm_file)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if result.returncode != 0:
            print(f"[build-translations] ERROR compiling {ts_file.name}: {result.stderr}", file=sys.stderr)
            return result.returncode
        print(f"[build-translations] OK: {ts_file.name} -> {qm_file.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
