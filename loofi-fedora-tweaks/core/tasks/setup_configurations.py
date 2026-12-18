"""Portable, data-only desktop setup intents and local setup progress."""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, List, Mapping, Sequence

from core.state.atomic_io import advisory_lock, atomic_write_json
from core.state.inventory import StateInventory
from core.tasks.tweak_profiles import TweakProfile, parse_profile
from core.tasks.tweaks import TweakState
from core.tweak_commands import values_equal
from services.software.installed_applications import InstalledApplication, InstalledInventory, validate_ref

SCHEMA = "loofi.setup/v1"
SCHEMA_V2 = "loofi.setup/v2"
SUPPORTED_SETUP_SCHEMAS = frozenset({SCHEMA, SCHEMA_V2})
ALLOWED_SETUP_SOURCES = frozenset({"flathub-user", "flathub-system", "rpmfusion-free", "rpmfusion-nonfree"})
ALLOWED_SNAPSHOT_KINDS = frozenset({"manual", "pre_upgrade", "post_upgrade"})
MAX_SETUP_BYTES = 256 * 1024
MAX_LIBRARY_BYTES = 1024 * 1024
MAX_SETUP_COUNT = 50
MAX_APPLICATIONS = 200
MAX_SETUP_STEPS = MAX_APPLICATIONS + 128
MAX_PROGRESS_RECORDS = 30
MAX_PROGRESS_BYTES = 256 * 1024
_SAFE_HINT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SAFE_PACKAGE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._-]{0,127}$")
_APP_STATUSES = frozenset({"present", "missing", "unavailable", "other_installation", "needs_target"})
_TWEAK_STATUSES = frozenset({"matches", "differs", "unavailable", "wrong_desktop"})


@dataclass(frozen=True)
class SetupApplication:
    source: str
    app_id: str
    ref: str
    installation: str = "system"
    source_hint: str = ""
    name: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"source": self.source, "app_id": self.app_id, "ref": self.ref,
                "installation": self.installation, "source_hint": self.source_hint, "name": self.name}

    @property
    def identity(self) -> str:
        return hashlib.sha256(f"{self.source}\0{self.installation}\0{self.ref}".encode()).hexdigest()[:24]


@dataclass(frozen=True)
class SetupDocument:
    name: str
    applications: tuple[SetupApplication, ...]
    profile: TweakProfile
    sources: tuple[str, ...] = ()
    origin: Mapping[str, str] | None = None

    def to_dict(self) -> dict[str, Any]:
        if not self.sources and not self.origin:
            return {"schema": SCHEMA, "name": self.name,
                    "applications": [item.to_dict() for item in self.applications],
                    "profile": self.profile.to_dict()}
        payload: dict[str, Any] = {
            "schema": SCHEMA_V2,
            "name": self.name,
            "applications": [item.to_dict() for item in self.applications],
            "profile": self.profile.to_dict(),
        }
        if self.sources:
            payload["sources"] = list(self.sources)
        if self.origin:
            payload["origin"] = {str(k): str(v) for k, v in sorted(self.origin.items())}
        return payload

    @property
    def digest(self) -> str:
        return hashlib.sha256(serialize_setup(self)).hexdigest()


@dataclass(frozen=True)
class SetupLibraryMetadata:
    """Local-only Blueprint 2.0 lineage and upgrade metadata (never alters portable digest)."""

    created_at: float = 0.0
    parent_id: str = ""
    fedora_version: str = ""
    snapshot_kind: str = "manual"
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "created_at": self.created_at,
            "parent_id": self.parent_id,
            "fedora_version": self.fedora_version,
            "snapshot_kind": self.snapshot_kind,
            "label": self.label,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> "SetupLibraryMetadata":
        if not isinstance(raw, Mapping):
            return cls()
        kind = str(raw.get("snapshot_kind", "manual") or "manual")
        if kind not in ALLOWED_SNAPSHOT_KINDS:
            kind = "manual"
        created = raw.get("created_at", 0.0)
        created_at = float(created) if isinstance(created, (int, float)) and not isinstance(created, bool) and math.isfinite(float(created)) else 0.0
        return cls(
            created_at=created_at,
            parent_id=str(raw.get("parent_id", "") or ""),
            fedora_version=str(raw.get("fedora_version", "") or ""),
            snapshot_kind=kind,
            label=str(raw.get("label", "") or ""),
        )


@dataclass(frozen=True)
class SetupComparisonEntry:
    kind: str
    identity: str
    title: str
    status: str
    desired: str = ""
    current: str = ""
    message: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"kind": self.kind, "identity": self.identity, "title": self.title,
                "status": self.status, "desired": self.desired, "current": self.current, "message": self.message}


@dataclass(frozen=True)
class SetupComparison:
    setup_id: str
    name: str
    sampled_at: float
    entries: tuple[SetupComparisonEntry, ...]
    errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"schema": "loofi.setup-comparison/v1", "setup_id": self.setup_id,
                "name": self.name, "sampled_at": self.sampled_at,
                "entries": [item.to_dict() for item in self.entries], "errors": list(self.errors)}


def _clean_text(value: object, *, label: str, limit: int, required: bool = True) -> str:
    if not isinstance(value, str):
        raise ValueError(f"Setup {label} must be text.")
    result = value.strip()
    if (required and not result) or len(result) > limit or any(ord(char) < 32 or ord(char) == 127 for char in result):
        raise ValueError(f"Setup {label} is invalid.")
    return result


def _parse_app(value: object) -> SetupApplication:
    if not isinstance(value, dict) or set(value) - {"source", "app_id", "ref", "installation", "source_hint", "name"}:
        raise ValueError("Setup contains an invalid application entry.")
    source = _clean_text(value.get("source"), label="application source", limit=16)
    app_id = _clean_text(value.get("app_id"), label="application id", limit=256)
    ref = _clean_text(value.get("ref"), label="application reference", limit=300)
    installation = _clean_text(value.get("installation", "system"), label="installation", limit=128)
    source_hint = _clean_text(value.get("source_hint", ""), label="source hint", limit=128, required=False)
    name = _clean_text(value.get("name", ""), label="application name", limit=256, required=False)
    if source == "fedora":
        if not _SAFE_PACKAGE.fullmatch(app_id) or ref != app_id or installation != "system":
            raise ValueError("Setup RPM identity is invalid or version-specific.")
    elif source == "flatpak":
        if (not validate_ref(ref) or ref.split("/")[1] != app_id
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,255}", app_id)):
            raise ValueError("Setup Flatpak identity is invalid.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", installation):
            raise ValueError("Setup Flatpak installation is invalid.")
    else:
        raise ValueError("Setup applications must use RPM or Flatpak.")
    if source_hint and not _SAFE_HINT.fullmatch(source_hint):
        raise ValueError("Setup source hints must be local identifiers, not URLs or paths.")
    return SetupApplication(source, app_id, ref, installation, source_hint, name)


def _parse_sources(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or len(value) > len(ALLOWED_SETUP_SOURCES):
        raise ValueError("Setup sources list is invalid.")
    parsed: list[str] = []
    for item in value:
        source_id = _clean_text(item, label="source", limit=32)
        if source_id not in ALLOWED_SETUP_SOURCES:
            raise ValueError(f"Setup source '{source_id}' is not supported.")
        if source_id not in parsed:
            parsed.append(source_id)
    return tuple(parsed)


def _parse_origin(value: object) -> dict[str, str] | None:
    if value is None:
        return None
    allowed_keys = {"fedora_version", "desktop", "deployment_mode", "snapshot_kind"}
    if not isinstance(value, dict) or set(value) - allowed_keys:
        raise ValueError("Setup origin metadata contains unsupported fields.")
    result: dict[str, str] = {}
    for key, raw in value.items():
        cleaned = _clean_text(raw, label=f"origin {key}", limit=64, required=False)
        if key == "snapshot_kind" and cleaned and cleaned not in ALLOWED_SNAPSHOT_KINDS:
            raise ValueError("Setup origin snapshot_kind is invalid.")
        if cleaned:
            result[key] = cleaned
    return result or None


def parse_setup(data: bytes) -> SetupDocument:
    """Parse a closed portable format (v1 or opt-in v2); embedded settings reuse the profile schema."""
    if not isinstance(data, bytes) or len(data) > MAX_SETUP_BYTES:
        raise ValueError("Setup file exceeds the size limit.")
    try:
        payload = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Setup file is not valid UTF-8 JSON.") from exc
    if not isinstance(payload, dict):
        raise ValueError("Setup file has an unsupported structure.")
    schema = payload.get("schema")
    if schema not in SUPPORTED_SETUP_SCHEMAS:
        if set(payload) != {"schema", "name", "applications", "profile"}:
            raise ValueError("Setup file has an unsupported structure.")
        raise ValueError("Unsupported setup version.")
    base_keys = {"schema", "name", "applications", "profile"}
    allowed_keys = base_keys if schema == SCHEMA else (base_keys | {"sources", "origin"})
    if not base_keys.issubset(payload) or (set(payload) - allowed_keys):
        raise ValueError("Setup file has an unsupported structure.")
    name = _clean_text(payload["name"], label="name", limit=128)
    raw_apps = payload["applications"]
    if not isinstance(raw_apps, list) or len(raw_apps) > MAX_APPLICATIONS:
        raise ValueError("Setup application list is invalid or too large.")
    applications = tuple(_parse_app(item) for item in raw_apps)
    identities = [(item.source, item.installation, item.ref) for item in applications]
    if len(set(identities)) != len(identities):
        raise ValueError("Setup contains duplicate application identities.")
    raw_profile = payload["profile"]
    if not isinstance(raw_profile, dict):
        raise ValueError("Setup settings profile is invalid.")
    profile = parse_profile(json.dumps(raw_profile, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    sources = _parse_sources(payload.get("sources")) if schema == SCHEMA_V2 else ()
    origin = _parse_origin(payload.get("origin")) if schema == SCHEMA_V2 else None
    return SetupDocument(name, applications, profile, sources=sources, origin=origin)


def serialize_setup(document: SetupDocument) -> bytes:
    payload = json.dumps(document.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    parse_setup(payload)
    return payload


def _validated_target_installations(value: object) -> dict[str, str]:
    if not isinstance(value, Mapping) or len(value) > MAX_APPLICATIONS:
        raise ValueError("Confirmed Flatpak targets are invalid.")
    result: dict[str, str] = {}
    for identity, installation in value.items():
        if (not isinstance(identity, str) or not re.fullmatch(r"[a-f0-9]{24}", identity)
                or not isinstance(installation, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", installation)):
            raise ValueError("Confirmed Flatpak targets are invalid.")
        result[identity] = installation
    return result


def _encoded_json_size(payload: object) -> int:
    return len(json.dumps(payload, indent=2, sort_keys=True, default=str).encode("utf-8"))


def available_flatpak_targets(ref: str, installations: Sequence[str],
                              reserved_targets: set[tuple[str, str]]) -> tuple[str, ...]:
    """Keep equal Flatpak refs in separate requested scopes separate on this host."""
    return tuple(item for item in dict.fromkeys(str(value) for value in installations)
                 if (ref, item) not in reserved_targets)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Setup file contains duplicate JSON keys.")
        result[key] = value
    return result


def setup_app_from_installed(app: InstalledApplication, *, name: str | None = None, source_hint: str = "") -> SetupApplication:
    """Retain stable user intent and installation scope without pinning a build."""
    if app.source == "fedora":
        return _parse_app({"source": "fedora", "app_id": app.app_id, "ref": app.ref,
                           "installation": "system", "source_hint": source_hint, "name": name or app.name})
    if app.source != "flatpak":
        raise ValueError("Only installed RPM and Flatpak applications can be saved.")
    return _parse_app({"source": "flatpak", "app_id": app.app_id, "ref": app.ref,
                       "installation": app.installation, "source_hint": source_hint, "name": name or app.name})


def compare_setup(document: SetupDocument, setup_id: str, inventory: InstalledInventory,
                  tweak_states: Sequence[TweakState], *, target_installations: Mapping[str, str] | None = None,
                  current_desktop: str | None = None, sampled_at: float | None = None) -> SetupComparison:
    """Compare one fresh local inventory against portable intent without mutations."""
    now = time.time() if sampled_at is None else float(sampled_at)
    if not math.isfinite(now) or now <= 0:
        raise ValueError("Comparison timestamp is invalid.")
    try:
        targets = _validated_target_installations(target_installations or {})
    except ValueError:
        targets = {}
    entries: list[SetupComparisonEntry] = []
    installed = inventory.applications
    for app in document.applications:
        title = app.name or app.app_id
        if app.source in inventory.unknown_sources:
            entries.append(SetupComparisonEntry("application", app.identity, title, "unavailable", message="Installation source could not be checked."))
            continue
        target = app.installation
        if app.source == "flatpak" and target not in {"user", "system"}:
            target = str(targets.get(app.identity, ""))
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", target):
                entries.append(SetupComparisonEntry("application", app.identity, title, "needs_target", message="Choose a local Flatpak installation."))
                continue
        scopes = sorted({item.installation for item in installed if item.source == app.source and item.ref == app.ref})
        if target in scopes:
            status = "present"
            message = "Application is already installed in the selected installation."
        elif scopes:
            status = "other_installation"
            message = "The same application is installed in a different installation."
        else:
            status = "missing"
            message = "Application is not installed in the selected installation."
        entries.append(SetupComparisonEntry("application", app.identity, title, status,
                                            desired=f"{app.source} · {target} · {app.ref}",
                                            current=f"{app.source} · {', '.join(scopes)} · {app.ref}" if scopes else "",
                                            message=message))

    host_desktop = _desktop_from_states(tweak_states) if current_desktop is None else str(current_desktop)
    if document.profile.settings and document.profile.desktop != host_desktop:
        for key, value in document.profile.settings:
            entries.append(SetupComparisonEntry("setting", key, key, "wrong_desktop", desired=value,
                                                message="This profile targets a different desktop."))
    else:
        states = {state.tweak.id: state for state in tweak_states}
        for key, value in document.profile.settings:
            state = states.get(key)
            if state is None or state.status != "ready":
                entries.append(SetupComparisonEntry("setting", key, state.tweak.title if state else key,
                                                    "unavailable", desired=value,
                                                    message=state.message if state else "Setting was not checked."))
                continue
            matches = values_equal(key, state.value, value)
            entries.append(SetupComparisonEntry("setting", key, state.tweak.title,
                                                "matches" if matches else "differs", desired=value,
                                                current=state.value, message="" if matches else "Current value differs from the saved setting."))
    return SetupComparison(setup_id, document.name, now, tuple(entries), inventory.errors)


def _desktop_from_states(states: Sequence[TweakState]) -> str:
    desktops = {state.tweak.desktop for state in states if state.tweak.desktop in {"gnome", "kde"}}
    return next(iter(desktops)) if len(desktops) == 1 else ""


@dataclass(frozen=True)
class SetupRevision:
    """Immutable local event. Portable documents are still addressed by digest."""

    revision_id: str
    variant_id: str
    original_id: str
    setup_id: str
    number: int
    created_at: float
    restored_from: str = ""


def _read_revisions(rows: object, documents: set[str]) -> tuple[SetupRevision, ...]:
    if not isinstance(rows, list) or not rows:
        raise ValueError("Invalid or unsupported Blueprint revision history.")
    seen: dict[str, SetupRevision] = {}
    heads: dict[str, SetupRevision] = {}
    for raw in rows:
        if not isinstance(raw, dict):
            raise ValueError("Invalid Blueprint revision.")
        try:
            row = SetupRevision(**raw)
        except TypeError as exc:
            raise ValueError("Invalid Blueprint revision fields.") from exc
        if (not all(isinstance(value, str) for value in (row.revision_id, row.variant_id, row.original_id, row.setup_id, row.restored_from))
                or not re.fullmatch(r"[a-f0-9]{32}", row.revision_id)
                or row.revision_id in seen or row.setup_id not in documents or row.original_id not in documents
                or type(row.number) is not int or type(row.created_at) not in (int, float)
                or not 0 < row.created_at < 253402214400):
            raise ValueError("Invalid Blueprint revision identity or timestamp.")
        head = heads.get(row.variant_id)
        if head is None:
            if row.number != 1 or row.variant_id != row.revision_id:
                raise ValueError("Invalid first Blueprint revision.")
        elif head.original_id != row.original_id or head.number + 1 != row.number or head.setup_id == row.setup_id:
            raise ValueError("Invalid Blueprint revision sequence.")
        if row.restored_from:
            source = seen.get(row.restored_from)
            if not source or source.variant_id != row.variant_id or source.setup_id != row.setup_id:
                raise ValueError("Invalid Blueprint restore source.")
        seen[row.revision_id] = heads[row.variant_id] = row
    return tuple(seen.values())


class SetupLibrary:
    """Bounded private store for portable setup documents."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or StateInventory().get("setup_library").path

    def _read(self) -> list[dict[str, Any]]:
        return self._load()[0]

    def _load(self) -> tuple[list[dict[str, Any]], str, tuple[SetupRevision, ...]]:
        if self.path.is_symlink():
            raise ValueError("Setup library must not be a symbolic link.")
        if not self.path.exists():
            return [], "", ()
        if self.path.stat().st_size > MAX_LIBRARY_BYTES:
            raise ValueError("Setup library exceeds the size limit.")
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
            raise ValueError("Setup library is unreadable.") from exc
        if (not isinstance(payload, dict) or payload.get("schema_id") != "loofi.setup-library"
                or type(payload.get("schema_version")) is not int or payload["schema_version"] not in {1, 2, 3}
                or not isinstance(payload.get("setups"), list) or len(payload["setups"]) > MAX_SETUP_COUNT):
            raise ValueError("Setup library format is invalid or unsupported.")
        schema_version = int(payload["schema_version"])
        if set(payload) - {"schema_id", "schema_version", "setups", "active_reference_id", "revisions"} or (
                schema_version < 3 and "revisions" in payload):
            raise ValueError("Setup library contains unsupported fields.")
        allowed_record_keys = {"id", "document"} if schema_version == 1 else {"id", "document", "metadata"}
        records = []
        for item in payload["setups"]:
            if (not isinstance(item, dict) or not {"id", "document"}.issubset(item)
                    or (set(item) - allowed_record_keys) or not isinstance(item["id"], str)):
                raise ValueError("Setup library contains an invalid record.")
            doc = parse_setup(json.dumps(item["document"], ensure_ascii=False, separators=(",", ":")).encode())
            digest = doc.digest
            if item["id"] != digest:
                raise ValueError("Setup library identity does not match its contents.")
            record: dict[str, Any] = {"id": digest, "document": doc.to_dict()}
            if "metadata" in item and isinstance(item["metadata"], dict):
                record["metadata"] = SetupLibraryMetadata.from_dict(item["metadata"]).to_dict()
            records.append(record)
        if len({item["id"] for item in records}) != len(records):
            raise ValueError("Setup library contains duplicate records.")
        ids = {item["id"] for item in records}
        revisions = _read_revisions(payload.get("revisions"), ids) if schema_version == 3 else ()
        active = payload.get("active_reference_id", "")
        if not isinstance(active, str) or (active and active not in ids):
            raise ValueError("Invalid active Blueprint reference.")
        return records, active, revisions

    def _write_library(self, records: list[dict[str, Any]], *, active_reference_id: str = "",
                       revisions: tuple[SetupRevision, ...] = ()) -> None:
        uses_v2 = bool(active_reference_id) or any("metadata" in item for item in records)
        payload: dict[str, Any] = {
            "schema_id": "loofi.setup-library",
            "schema_version": 2 if uses_v2 else 1,
            "setups": records,
        }
        if revisions:
            payload["schema_version"] = 3
            payload["revisions"] = [asdict(row) for row in revisions]
            _read_revisions(payload["revisions"], {item["id"] for item in records})
        if active_reference_id:
            payload["active_reference_id"] = active_reference_id
        if _encoded_json_size(payload) > MAX_LIBRARY_BYTES:
            raise ValueError("Setup library exceeds the size limit.")
        atomic_write_json(self.path, payload, mode=0o600)

    def list(self, query: str = "") -> tuple[tuple[str, SetupDocument], ...]:
        return self.snapshot(query)[0]

    def snapshot(self, query: str = "") -> tuple[tuple[tuple[str, SetupDocument], ...], tuple[SetupRevision, ...], str]:
        """Read documents, chronology and active reference from one file generation."""
        needle = query.strip().casefold()
        records, active, rows = self._load()
        result = []
        for item in records:
            doc = parse_setup(json.dumps(item["document"], ensure_ascii=False).encode())
            searchable = " ".join((doc.name, *(app.name + " " + app.app_id for app in doc.applications),
                                   *(key for key, _value in doc.profile.settings))).casefold()
            if not needle or needle in searchable:
                result.append((item["id"], doc))
        return tuple(sorted(result, key=lambda item: (item[1].name.casefold(), item[0]))), rows, active

    def get(self, setup_id: str) -> SetupDocument:
        for identifier, document in self.list():
            if identifier == setup_id:
                return document
        raise ValueError("Setup was not found in the local library.")

    def add(
        self,
        document: SetupDocument,
        *,
        parent_id: str = "",
        fedora_version: str = "",
        snapshot_kind: str = "manual",
        label: str = "",
        created_at: float | None = None,
    ) -> str:
        parsed = parse_setup(serialize_setup(document))
        identifier = parsed.digest
        if snapshot_kind not in ALLOWED_SNAPSHOT_KINDS:
            raise ValueError("Setup snapshot_kind is invalid.")
        has_meta = bool(parent_id or fedora_version or label or snapshot_kind != "manual" or created_at is not None)
        with advisory_lock(self.path):
            records, active_ref, revisions = self._load()
            if any(item["id"] == identifier for item in records):
                return identifier
            if len(records) >= MAX_SETUP_COUNT:
                raise ValueError("Setup library is full; remove an entry before adding another.")
            entry: dict[str, Any] = {"id": identifier, "document": parsed.to_dict()}
            if has_meta:
                entry["metadata"] = SetupLibraryMetadata(
                    created_at=float(created_at if created_at is not None else time.time()),
                    parent_id=parent_id,
                    fedora_version=fedora_version,
                    snapshot_kind=snapshot_kind,
                    label=label,
                ).to_dict()
            self._write_library(records + [entry], active_reference_id=active_ref, revisions=revisions)
        return identifier

    def metadata(self, setup_id: str) -> SetupLibraryMetadata:
        for item in self._read():
            if item["id"] == setup_id:
                return SetupLibraryMetadata.from_dict(item.get("metadata"))
        raise ValueError("Setup was not found in the local library.")

    def history(self, setup_id: str) -> tuple[tuple[str, SetupDocument, SetupLibraryMetadata], ...]:
        """Return version lineage from newest (`setup_id`) back through `parent_id` links."""
        records = {item["id"]: item for item in self._read()}
        if setup_id not in records:
            raise ValueError("Setup was not found in the local library.")
        chain: list[tuple[str, SetupDocument, SetupLibraryMetadata]] = []
        visited: set[str] = set()
        current_id = setup_id
        while current_id and current_id in records and current_id not in visited:
            visited.add(current_id)
            item = records[current_id]
            doc = parse_setup(json.dumps(item["document"], ensure_ascii=False).encode())
            meta = SetupLibraryMetadata.from_dict(item.get("metadata"))
            chain.append((current_id, doc, meta))
            current_id = meta.parent_id
        return tuple(chain)

    def get_active_reference(self) -> str:
        return self._load()[1]

    def revisions(self, variant_id: str = "") -> tuple[SetupRevision, ...]:
        """Chronological local revisions only. Legacy snapshots have no invented events."""
        rows = self._load()[2]
        return tuple(row for row in rows if not variant_id or row.variant_id == variant_id)

    def save_revision(self, original_id: str, document: SetupDocument, *,
                      previous: SetupRevision | None = None, restored_from: str = "") -> SetupRevision:
        """Create a variant or append to the observed head in a single atomic write."""
        parsed = parse_setup(serialize_setup(document))
        identifier = parsed.digest
        with advisory_lock(self.path):
            records, active, rows = self._load()
            ids = {item["id"] for item in records}
            if original_id not in ids:
                raise ValueError("Original configuration is no longer available.")
            if previous:
                head = next((row for row in reversed(rows) if row.variant_id == previous.variant_id), None)
                if previous != head or previous.original_id != original_id:
                    raise ValueError("This variant changed. Reload its history before saving.")
                if identifier == previous.setup_id:
                    return previous
            if identifier not in ids:
                if len(records) >= MAX_SETUP_COUNT:
                    raise ValueError(f"Library limit of {MAX_SETUP_COUNT} distinct configurations reached. Remove an unused configuration.")
                records.append({"id": identifier, "document": parsed.to_dict()})
            revision_id = uuid.uuid4().hex
            row = SetupRevision(revision_id, previous.variant_id if previous else revision_id, original_id,
                                identifier, previous.number + 1 if previous else 1, time.time(), restored_from)
            self._write_library(records, active_reference_id=active, revisions=(*rows, row))
            return row

    def restore_revision(self, previous: SetupRevision, source: SetupRevision) -> SetupRevision:
        if source.variant_id != previous.variant_id:
            raise ValueError("Choose a revision of this variant.")
        return self.save_revision(previous.original_id, self.get(source.setup_id), previous=previous,
                                  restored_from=source.revision_id)

    def review_binding(self, setup_id: str, revision: SetupRevision | None = None) -> str:
        records, active, rows = self._load()
        if setup_id not in {item["id"] for item in records}:
            raise ValueError("This configuration is no longer available.")
        if revision is not None:
            latest = next((row for row in reversed(rows) if row.variant_id == revision.variant_id), None)
            if revision != latest or revision.setup_id != setup_id:
                raise ValueError("This revision changed. Select the current variant and review it again.")
        if not active and not revision:
            return ""
        key = (setup_id, active, revision.variant_id if revision else "", revision.revision_id if revision else "")
        return hashlib.sha256("|".join(key).encode()).hexdigest()

    def set_active_reference(self, setup_id: str | None) -> None:
        with advisory_lock(self.path):
            records, _, revisions = self._load()
            if setup_id is not None and not any(item["id"] == setup_id for item in records):
                raise ValueError("Setup was not found in the local library.")
            self._write_library(records, active_reference_id=setup_id or "", revisions=revisions)

    def upgrade_checkpoints(self) -> dict[str, tuple[str, SetupDocument, SetupLibraryMetadata]]:
        """Return the latest pre_upgrade and post_upgrade entries if saved."""
        found: dict[str, tuple[str, SetupDocument, SetupLibraryMetadata]] = {}
        for item in self._read():
            meta = SetupLibraryMetadata.from_dict(item.get("metadata"))
            if meta.snapshot_kind not in {"pre_upgrade", "post_upgrade"}:
                continue
            doc = parse_setup(json.dumps(item["document"], ensure_ascii=False).encode())
            existing = found.get(meta.snapshot_kind)
            if existing is None or meta.created_at >= existing[2].created_at:
                found[meta.snapshot_kind] = (item["id"], doc, meta)
        return found

    def remove(self, setup_id: str) -> None:
        with advisory_lock(self.path):
            records, active_ref, revisions = self._load()
            if (any(setup_id in {row.original_id, row.setup_id} for row in revisions)
                    or any(item.get("metadata", {}).get("parent_id") == setup_id for item in records)):
                raise ValueError("This configuration is part of a saved version history and cannot be removed.")
            remaining = [item for item in records if item["id"] != setup_id]
            if len(remaining) == len(records):
                raise ValueError("Setup was not found in the local library.")
            if active_ref == setup_id:
                active_ref = ""
            self._write_library(remaining, active_reference_id=active_ref, revisions=revisions)


def _validate_binding(binding: str) -> None:
    if not isinstance(binding, str) or (binding and not re.fullmatch(r"[a-f0-9]{64}", binding)):
        raise ValueError("Invalid Blueprint review binding.")


class SetupProgressStore:
    """Private crash-safe local progress references, never imported as approval."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or StateInventory().get("setup_runs").path

    def list(self) -> tuple[dict[str, Any], ...]:
        if self.path.is_symlink():
            raise ValueError("Setup progress store must not be a symbolic link.")
        if not self.path.exists():
            return ()
        if self.path.stat().st_size > MAX_PROGRESS_BYTES:
            raise ValueError("Setup progress store exceeds the size limit.")
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
            raise ValueError("Setup progress is unreadable.") from exc
        records = payload.get("runs") if isinstance(payload, dict) else None
        if (not isinstance(payload, dict) or payload.get("schema_id") != "loofi.setup-runs" or type(payload.get("schema_version")) is not int
                or payload["schema_version"] != 1 or not isinstance(records, list) or len(records) > MAX_PROGRESS_RECORDS):
            raise ValueError("Setup progress format is invalid or unsupported.")
        for item in records:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                raise ValueError("Setup progress contains an invalid record.")
            _validated_target_installations(item.get("target_installations", {}))
            _validate_binding(item.get("review_binding", ""))
            started_at = item.get("started_at")
            try:
                valid_started_at = isinstance(started_at, (int, float)) and not isinstance(started_at, bool) and math.isfinite(float(started_at)) and started_at > 0
            except (OverflowError, TypeError, ValueError):
                valid_started_at = False
            if (not valid_started_at
                    or not isinstance(item.get("status"), str) or item.get("status") not in {"running", "partial", "completed"}
                    or not re.fullmatch(r"[a-f0-9]{64}", str(item.get("setup_id", "")))
                    or not re.fullmatch(r"[a-f0-9]{64}", str(item.get("setup_digest", "")))
                    or item.get("setup_id") != item.get("setup_digest")
                    or not isinstance(item.get("steps"), dict) or not item["steps"] or len(item["steps"]) > MAX_SETUP_STEPS):
                raise ValueError("Setup progress contains an invalid record.")
            try:
                if str(uuid.UUID(item["id"])) != item["id"]:
                    raise ValueError("Setup progress contains an invalid record.")
            except (TypeError, ValueError, AttributeError) as exc:
                raise ValueError("Setup progress contains an invalid record.") from exc
            for step, state in item["steps"].items():
                if (not isinstance(step, str) or not isinstance(state, dict)
                        or not re.fullmatch(r"(?:app:[a-f0-9]{24}|setting:[A-Za-z0-9][A-Za-z0-9._-]{0,127})", step)
                        or not isinstance(state.get("status"), str)
                        or state.get("status") not in {"not_started", "running", "succeeded", "satisfied", "failed", "skipped", "unavailable", "interrupted"}):
                    raise ValueError("Setup progress contains an invalid step.")
                for reference in ("plan_id", "run_id"):
                    value = state.get(reference, "")
                    if not isinstance(value, str) or len(value) > 128 or any(ord(char) < 32 or ord(char) == 127 for char in value):
                        raise ValueError("Setup progress contains an invalid action reference.")
        return tuple(records)

    def start(self, setup_id: str, setup_digest: str, steps: Sequence[str], *,
              target_installations: Mapping[str, str] | None = None, review_binding: str = "") -> str:
        _validate_binding(review_binding)
        if (not isinstance(setup_id, str) or not isinstance(setup_digest, str)
                or not re.fullmatch(r"[a-f0-9]{64}", setup_id) or setup_id != setup_digest):
            raise ValueError("Setup identity is invalid.")
        if (not isinstance(steps, (tuple, list)) or not steps or len(steps) > MAX_SETUP_STEPS
                or any(not isinstance(step, str) or not re.fullmatch(r"(?:app:[a-f0-9]{24}|setting:[A-Za-z0-9][A-Za-z0-9._-]{0,127})", step) for step in steps)
                or len(set(steps)) != len(steps)):
            raise ValueError("Setup progress steps are invalid.")
        targets = _validated_target_installations(target_installations or {})
        record_id = str(uuid.uuid4())
        record = {"id": record_id, "review_binding": review_binding, "setup_id": setup_id, "setup_digest": setup_digest,
                  "started_at": time.time(), "status": "running", "target_installations": targets,
                  "steps": {step: {"status": "not_started"} for step in steps}}
        with advisory_lock(self.path):
            records = list(self.list())
            self._write(records + [record], protected_id=record_id)
        return record_id

    def update(self, run_id: str, step: str, status: str, *, plan_id: str = "", action_run_id: str = "") -> None:
        if not isinstance(status, str) or status not in {"not_started", "running", "succeeded", "satisfied", "failed", "skipped", "unavailable", "interrupted"}:
            raise ValueError("Setup step status is invalid.")
        if any(not isinstance(value, str) or len(value) > 128 or any(ord(char) < 32 or ord(char) == 127 for char in value)
               for value in (plan_id, action_run_id)):
            raise ValueError("Setup action reference is invalid.")
        with advisory_lock(self.path):
            records = [dict(item) for item in self.list()]
            record = next((item for item in records if item.get("id") == run_id), None)
            if record is None or step not in record.get("steps", {}):
                raise ValueError("Setup run or step was not found.")
            row = dict(record["steps"][step])
            row.update(status=status, updated_at=time.time())
            if plan_id:
                row["plan_id"] = plan_id
            if action_run_id:
                row["run_id"] = action_run_id
            record["steps"][step] = row
            states = [value.get("status") for value in record["steps"].values()]
            if all(value in {"succeeded", "satisfied"} for value in states):
                record["status"] = "completed"
            elif any(value in {"failed", "unavailable", "interrupted", "skipped"} for value in states):
                record["status"] = "partial"
            else:
                record["status"] = "running"
            self._write(records, protected_id=run_id)

    def prune_inactive(self, *, keep_recent: int = 10) -> int:
        """Safely prune completed or abandoned partial runs so the 30-record store cannot deadlock."""
        with advisory_lock(self.path):
            records = list(self.list())
            active = [item for item in records if item.get("status") == "running"]
            inactive = [item for item in records if item.get("status") != "running"]
            retained_inactive = inactive[-max(0, keep_recent) :] if keep_recent > 0 else []
            kept = sorted(active + retained_inactive, key=lambda item: float(item.get("started_at", 0.0)))
            removed = len(records) - len(kept)
            if removed > 0:
                atomic_write_json(
                    self.path,
                    {"schema_id": "loofi.setup-runs", "schema_version": 1, "runs": kept},
                    mode=0o600,
                )
            return removed

    def _write(self, records: List[dict[str, Any]], *, protected_id: str) -> None:
        kept: List[dict[str, Any]] = records.copy()
        while True:
            payload = {"schema_id": "loofi.setup-runs", "schema_version": 1,
                       "runs": kept[-MAX_PROGRESS_RECORDS:]}
            if len(kept) <= MAX_PROGRESS_RECORDS and _encoded_json_size(payload) <= MAX_PROGRESS_BYTES:
                atomic_write_json(self.path, payload, mode=0o600)
                return
            removable = next((index for index, item in enumerate(kept)
                              if item.get("id") != protected_id and item.get("status") == "completed"), None)
            if removable is None:
                raise ValueError("Setup progress store is full; remove completed history before starting another review.")
            kept.pop(removable)

    def reconcile(self, setup_id: str, setup_digest: str, comparison: SetupComparison, *, active_run_id: str = "",
                  target_installations: Mapping[str, str] | None = None, review_binding: str = "") -> None:
        """Close old attempts from fresh observations without replaying an action."""
        if (not isinstance(setup_id, str) or not isinstance(setup_digest, str)
                or not re.fullmatch(r"[a-f0-9]{64}", setup_id) or setup_id != setup_digest
                or comparison.setup_id != setup_id):
            raise ValueError("Setup reconciliation identity is invalid.")
        current_targets = _validated_target_installations(target_installations or {})
        observed = {
            f"app:{entry.identity}" if entry.kind == "application" else f"setting:{entry.identity}": entry.status
            for entry in comparison.entries if entry.kind in {"application", "setting"}
        }
        with advisory_lock(self.path):
            records = [dict(item) for item in self.list()]
            changed = False
            for record in records:
                if record.get("review_binding", "") != review_binding:
                    continue
                if record.get("setup_id") != setup_id or record.get("setup_digest") != setup_digest:
                    continue
                if record.get("status") not in {"running", "partial"}:
                    continue
                is_active = bool(active_run_id) and record.get("id") == active_run_id
                previous_targets = _validated_target_installations(record.get("target_installations", {}))
                steps = {key: dict(value) for key, value in record["steps"].items()}
                for step, state in steps.items():
                    status = state.get("status")
                    if status not in {"not_started", "running"}:
                        continue
                    if step.startswith("app:"):
                        identity = step.partition(":")[2]
                        if previous_targets.get(identity) != current_targets.get(identity):
                            state.update(status="unavailable", updated_at=time.time(),
                                         message="Confirmed Flatpak target changed since this review.")
                            changed = True
                            continue
                    current = observed.get(step)
                    if current in {"present", "matches"}:
                        state.update(status="satisfied", updated_at=time.time())
                        changed = True
                    elif status == "running":
                        replacement = "interrupted" if current in {"missing", "other_installation", "differs"} else "unavailable"
                        state.update(status=replacement, updated_at=time.time())
                        changed = True
                record["steps"] = steps
                states = [value.get("status") for value in steps.values()]
                if all(status in {"succeeded", "satisfied"} for status in states):
                    record["status"] = "completed"
                elif is_active and not any(status in {"failed", "unavailable", "interrupted", "skipped"} for status in states):
                    record["status"] = "running"
                else:
                    record["status"] = "partial"
                record["updated_at"] = time.time()
                changed = True
            if changed:
                self._write(records, protected_id=active_run_id)


def compare_profile(document: SetupDocument, setup_id: str, states: Sequence[TweakState], *, sampled_at: float | None = None) -> SetupComparison:
    return compare_setup(document, setup_id, InstalledInventory(), states, sampled_at=sampled_at)
