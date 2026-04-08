from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path


DEFAULT_CATALOG_URL = "https://retrogamesets.fr/softs/games.zip"

DEFAULT_SOURCE = {
    "id": "rgsx",
    "name": "RGSX",
    "kind": "rgsx_default",
    "location": DEFAULT_CATALOG_URL,
    "enabled": True,
    "sync_strategy": "replace",
    "last_sync_at": None,
    "last_sync_status": "never",
    "last_error": "",
}

SOURCE_DEFAULTS = {
    "name": "",
    "kind": "zip_url",
    "location": "",
    "enabled": True,
    "sync_strategy": "replace",
    "last_sync_at": None,
    "last_sync_status": "never",
    "last_error": "",
}

DEFAULT_SETTINGS = {
    "roms_root": "",
    "concurrent_downloads": 1,
    "overwrite_policy": "skip",
}


def package_root() -> Path:
    return Path(__file__).resolve().parents[1]


def config_root() -> Path:
    override = os.environ.get("EMUDECK_RGSX_CONFIG_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".config" / "emudeck-rgsx"


def data_root() -> Path:
    override = os.environ.get("EMUDECK_RGSX_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".local" / "share" / "emudeck-rgsx"


def state_root() -> Path:
    return data_root() / "data"


def catalogs_root() -> Path:
    return state_root() / "catalog"


def catalog_source_dir(source_id: str) -> Path:
    return catalogs_root() / source_id


def games_dir(source_id: str) -> Path:
    return catalog_source_dir(source_id) / "games"


def images_dir(source_id: str) -> Path:
    return catalog_source_dir(source_id) / "images"


def systems_file(source_id: str) -> Path:
    return catalog_source_dir(source_id) / "systems_list.json"


def settings_file() -> Path:
    return config_root() / "settings.json"


def sources_file() -> Path:
    return config_root() / "sources.json"


def queue_file() -> Path:
    return state_root() / "queue.json"


def history_file() -> Path:
    return state_root() / "history.json"


def default_roms_root() -> Path:
    override = os.environ.get("EMUDECK_RGSX_ROMS_ROOT")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / "Emulation" / "roms"


def ensure_directories() -> None:
    for path in (config_root(), state_root(), catalogs_root()):
        path.mkdir(parents=True, exist_ok=True)


def _read_json(path: Path, fallback):
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return fallback


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


def load_settings() -> dict:
    ensure_directories()
    data = _read_json(settings_file(), {})
    if not isinstance(data, dict):
        data = {}
    merged = dict(DEFAULT_SETTINGS)
    merged.update(data)
    return merged


def save_settings(settings: dict) -> dict:
    merged = dict(DEFAULT_SETTINGS)
    merged.update(settings or {})
    ensure_directories()
    _write_json(settings_file(), merged)
    return merged


def load_sources() -> list[dict]:
    ensure_directories()
    data = _read_json(sources_file(), None)
    if not isinstance(data, list) or not data:
        return [dict(DEFAULT_SOURCE)]
    return [_normalize_source(source) for source in data if isinstance(source, dict)]


def save_sources(sources: list[dict]) -> list[dict]:
    ensure_directories()
    payload = [_normalize_source(source) for source in (sources or [dict(DEFAULT_SOURCE)]) if isinstance(source, dict)]
    _write_json(sources_file(), payload)
    return payload


def update_source_status(source_id: str, **changes) -> list[dict]:
    sources = load_sources()
    updated = []
    for source in sources:
        if source.get("id") == source_id:
            merged = dict(source)
            merged.update(changes)
            updated.append(merged)
        else:
            updated.append(source)
    save_sources(updated)
    return updated


def get_source(source_id: str) -> dict | None:
    for source in load_sources():
        if source.get("id") == source_id:
            return source
    return None


def upsert_source(source: dict) -> list[dict]:
    normalized = _normalize_source(source)
    sources = load_sources()
    updated = []
    matched = False
    for existing in sources:
        if existing.get("id") == normalized["id"]:
            merged = dict(existing)
            merged.update(normalized)
            updated.append(merged)
            matched = True
        else:
            updated.append(existing)
    if not matched:
        updated.append(normalized)
    save_sources(updated)
    return updated


def delete_source(source_id: str) -> list[dict]:
    sources = load_sources()
    kept = [source for source in sources if source.get("id") != source_id or source.get("id") == "rgsx"]
    if not kept:
        kept = [dict(DEFAULT_SOURCE)]
    save_sources(kept)
    return kept


def source_display_name(source_id: str) -> str:
    source = get_source(source_id)
    return source.get("name") if source else source_id


def _normalize_source(source: dict) -> dict:
    merged = dict(SOURCE_DEFAULTS)
    merged.update(source or {})
    merged["id"] = merged.get("id") or _make_source_id(merged.get("name") or merged.get("location") or "source")
    merged["name"] = (merged.get("name") or merged["id"]).strip()
    merged["kind"] = merged.get("kind") or "zip_url"
    merged["location"] = (merged.get("location") or "").strip()
    merged["enabled"] = bool(merged.get("enabled", True))
    return merged


def _make_source_id(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not base:
        base = f"source-{uuid.uuid4().hex[:8]}"
    return base
