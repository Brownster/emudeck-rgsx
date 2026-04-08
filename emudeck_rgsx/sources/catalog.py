from __future__ import annotations

import glob
import json
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

import requests

from ..platforms.paths import resolve_platform_destination
from ..storage import config

SOURCE_SUFFIXES = ("Archive", "LolRoms", "Torrent", "1Fichier")


def _read_json(path: Path, fallback):
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return fallback


def _enabled_sources() -> list[dict]:
    return [source for source in config.load_sources() if source.get("enabled", True)]


def list_storage_targets() -> dict:
    configured = config.load_settings()
    default_roms_root = Path(configured.get("roms_root") or config.default_roms_root()).expanduser().resolve()
    seen: set[str] = set()
    targets: list[dict] = []

    def add_target(path: Path, label: str, kind: str, exists_only: bool = False) -> None:
        resolved = path.expanduser().resolve()
        exists = resolved.is_dir()
        if exists_only and not exists:
            return
        key = str(resolved)
        if key in seen:
            return
        seen.add(key)
        targets.append({"path": key, "label": label, "kind": kind, "exists": exists})

    add_target(default_roms_root, "Configured ROMs folder", "configured")

    for candidate in (
        Path.home() / "Emulation" / "roms",
        Path("/home/deck/Emulation/roms"),
    ):
        add_target(candidate, "Steam Deck internal storage", "internal", exists_only=True)

    for pattern in (
        "/run/media/*/Emulation/roms",
        "/media/*/Emulation/roms",
        "/mnt/*/Emulation/roms",
    ):
        for match in sorted(glob.glob(pattern)):
            match_path = Path(match)
            mount_name = match_path.parts[-3] if len(match_path.parts) >= 3 else match_path.name
            add_target(match_path, f"Removable storage: {mount_name}", "removable", exists_only=True)

    return {"default_path": str(default_roms_root), "targets": targets}


def sync_catalog(catalog_url: str | None = None, source_id: str | None = None) -> dict:
    config.ensure_directories()
    synced = []
    failures = []
    targets = _enabled_sources()
    if source_id:
        targets = [source for source in targets if source.get("id") == source_id]
    if not targets:
        raise ValueError("No enabled sources matched the sync request")

    for source in targets:
        try:
            result = _sync_source(source, catalog_url if source_id else None)
            synced.append(result)
        except Exception as exc:
            config.update_source_status(
                source["id"],
                last_sync_at=datetime.now(timezone.utc).isoformat(),
                last_sync_status="failed",
                last_error=str(exc),
            )
            failures.append({"source_id": source["id"], "source_name": source["name"], "error": str(exc)})

    return {
        "available": bool(synced),
        "sources_synced": synced,
        "failures": failures,
        "platform_count": len(load_platforms()),
    }


def _sync_source(source: dict, override_url: str | None = None) -> dict:
    source_url = (override_url or source.get("location") or config.DEFAULT_CATALOG_URL).strip()
    if not source_url:
        raise ValueError("source location is empty")

    cache_dir = config.catalog_source_dir(source["id"])
    shutil.rmtree(cache_dir, ignore_errors=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    kind = source.get("kind") or "zip_url"
    if kind in {"rgsx_default", "zip_url"}:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as handle:
            zip_path = Path(handle.name)
        try:
            response = requests.get(source_url, timeout=120, stream=True)
            response.raise_for_status()
            with zip_path.open("wb") as out:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        out.write(chunk)
            _extract_zip(zip_path, cache_dir)
        finally:
            zip_path.unlink(missing_ok=True)
    elif kind == "zip_file":
        _extract_zip(Path(source_url).expanduser().resolve(), cache_dir)
    elif kind in {"directory", "rgsx_cache"}:
        source_dir = Path(source_url).expanduser().resolve()
        if not source_dir.is_dir():
            raise FileNotFoundError(f"Source directory does not exist: {source_dir}")
        _copy_catalog_directory(source_dir, cache_dir)
    else:
        raise ValueError(f"Unsupported source kind: {kind}")

    _validate_catalog(cache_dir)
    config.update_source_status(
        source["id"],
        last_sync_at=datetime.now(timezone.utc).isoformat(),
        last_sync_status="ready",
        last_error="",
    )
    return {
        "source_id": source["id"],
        "source_name": source["name"],
        "kind": kind,
        "location": source_url,
    }


def _extract_zip(zip_path: Path, cache_dir: Path) -> None:
    with zipfile.ZipFile(zip_path, "r") as archive:
        archive.extractall(cache_dir)


def _copy_catalog_directory(source_dir: Path, cache_dir: Path) -> None:
    systems_path = source_dir / "systems_list.json"
    games_path = source_dir / "games"
    if systems_path.exists() and games_path.exists():
        shutil.copy2(systems_path, cache_dir / "systems_list.json")
        shutil.copytree(games_path, cache_dir / "games", dirs_exist_ok=True)
        if (source_dir / "images").is_dir():
            shutil.copytree(source_dir / "images", cache_dir / "images", dirs_exist_ok=True)
        return
    raise FileNotFoundError(f"Directory is not an extracted RGSX-compatible catalog: {source_dir}")


def _validate_catalog(cache_dir: Path) -> None:
    systems_path = cache_dir / "systems_list.json"
    games_path = cache_dir / "games"
    if not systems_path.is_file():
        raise FileNotFoundError("systems_list.json missing from synced source")
    if not games_path.is_dir():
        raise FileNotFoundError("games directory missing from synced source")


def catalog_status() -> dict:
    sources = config.load_sources()
    statuses = []
    available = False
    for source in sources:
        systems_path = config.systems_file(source["id"])
        source_available = systems_path.exists()
        available = available or source_available
        statuses.append(
            {
                **source,
                "available": source_available,
                "systems_path": str(systems_path),
                "games_path": str(config.games_dir(source["id"])),
                "images_path": str(config.images_dir(source["id"])),
            }
        )
    return {
        "available": available,
        "sources": statuses,
    }


def load_platforms() -> list[dict]:
    merged: dict[str, dict] = {}
    for source in _enabled_sources():
        for platform in _source_platforms(source):
            folder = platform.get("folder") or platform.get("platform_name")
            if not folder:
                continue
            entry = merged.setdefault(
                folder,
                {
                    "id": folder,
                    "platform_name": _display_platform_name(platform.get("platform_name") or folder),
                    "folder": folder,
                    "games_count": 0,
                    "source_count": 0,
                    "source_ids": [],
                    "source_names": [],
                    "image_path": "",
                },
            )
            entry["games_count"] += platform.get("games_count", 0)
            if source["id"] not in entry["source_ids"]:
                entry["source_ids"].append(source["id"])
            if source["name"] not in entry["source_names"]:
                entry["source_names"].append(source["name"])
            entry["source_count"] = len(entry["source_ids"])
            if not entry["image_path"] and platform.get("platform_image"):
                entry["image_path"] = f"/api/images/{source['id']}/{platform['platform_image']}"
    return sorted(merged.values(), key=lambda item: item["platform_name"].lower())


def load_games(platform_id: str) -> list[dict]:
    merged: dict[str, dict] = {}
    for source in _enabled_sources():
        for platform in _matching_platforms(source, platform_id):
            for game in _source_games(source, platform):
                raw_name = game["name"]
                canonical_name = _canonical_game_name(raw_name)
                if not canonical_name:
                    continue
                display_name = _display_game_name(raw_name)
                variant = {
                    "source_id": source["id"],
                    "source_name": source["name"],
                    "platform_name": platform.get("platform_name") or platform_id,
                    "platform_folder": platform.get("folder") or platform_id,
                    "raw_name": raw_name,
                    "display_name": display_name,
                    "url": game.get("url") or "",
                    "size": game.get("size") or "",
                }
                entry = merged.setdefault(
                    canonical_name,
                    {
                        "id": canonical_name,
                        "name": display_name,
                        "size": "",
                        "variant_count": 0,
                        "source_names": [],
                        "variants": [],
                    },
                )
                entry["variants"].append(variant)
                entry["variant_count"] = len(entry["variants"])
                if variant["source_name"] not in entry["source_names"]:
                    entry["source_names"].append(variant["source_name"])

    results = []
    for item in merged.values():
        variants = sorted(item["variants"], key=lambda variant: (variant["source_name"].lower(), variant["display_name"].lower()))
        item["variants"] = variants
        if len(variants) == 1:
            item["size"] = variants[0].get("size") or ""
        else:
            item["size"] = f"{len(variants)} sources"
        results.append(item)
    return sorted(results, key=lambda item: item["name"].lower())


def image_path(source_id: str, image_name: str) -> Path | None:
    if not image_name:
        return None
    source = config.get_source(source_id)
    if not source:
        return None
    path = (config.images_dir(source["id"]) / image_name).resolve()
    if path.is_file() and str(path).startswith(str(config.images_dir(source["id"]).resolve())):
        return path
    return None


def resolve_destination(platform_id: str, roms_root_override: str | None = None) -> Path:
    platforms = load_platforms()
    platform = next((item for item in platforms if item.get("id") == platform_id or item.get("folder") == platform_id), None)
    folder = platform.get("folder") if platform else platform_id
    selected_roms_root = Path(roms_root_override or config.load_settings().get("roms_root") or config.default_roms_root()).expanduser().resolve()
    return resolve_platform_destination(selected_roms_root, folder)


def systems_catalog_file(source_id: str) -> Path | None:
    source = config.get_source(source_id)
    if not source:
        return None
    path = config.systems_file(source_id).resolve()
    if path.is_file() and str(path).startswith(str(config.catalog_source_dir(source_id).resolve())):
        return path
    return None


def game_catalog_file(source_id: str, platform_id: str) -> Path | None:
    source = config.get_source(source_id)
    if not source:
        return None
    for platform in _source_platforms(source):
        folder = platform.get("folder") or platform.get("platform_name")
        if folder != platform_id and platform.get("platform_name") != platform_id:
            continue
        candidates = [config.games_dir(source_id) / f"{platform.get('platform_name')}.json"]
        if platform.get("folder"):
            candidates.append(config.games_dir(source_id) / f"{platform['folder']}.json")
        for candidate in candidates:
            resolved = candidate.resolve()
            if resolved.is_file() and str(resolved).startswith(str(config.catalog_source_dir(source_id).resolve())):
                return resolved
    return None


def _source_platforms(source: dict) -> list[dict]:
    platforms = _read_json(config.systems_file(source["id"]), [])
    if not isinstance(platforms, list):
        return []
    games_path = config.games_dir(source["id"])
    result = []
    for platform in platforms:
        if not isinstance(platform, dict):
            continue
        entry = dict(platform)
        if "platform_image" not in entry:
            entry["platform_image"] = entry.get("system_image", "")
        if "folder" not in entry:
            entry["folder"] = entry.get("dossier") or entry.get("folder_name") or entry.get("platform_name")
        platform_name = entry.get("platform_name")
        if not platform_name:
            continue
        game_file = games_path / f"{platform_name}.json"
        if not game_file.exists() and entry.get("folder"):
            game_file = games_path / f"{entry['folder']}.json"
        game_count = 0
        if game_file.exists():
            games = _read_json(game_file, [])
            if isinstance(games, list):
                game_count = len(games)
            elif isinstance(games, dict) and isinstance(games.get("games"), list):
                game_count = len(games["games"])
        entry["games_count"] = game_count
        result.append(entry)
    return result


def _matching_platforms(source: dict, platform_id: str) -> list[dict]:
    matches = []
    for platform in _source_platforms(source):
        folder = platform.get("folder") or platform.get("platform_name")
        if folder == platform_id or platform.get("platform_name") == platform_id:
            matches.append(platform)
    return matches


def _source_games(source: dict, platform: dict) -> list[dict]:
    platform_name = platform.get("platform_name") or ""
    candidates = [config.games_dir(source["id"]) / f"{platform_name}.json"]
    if platform.get("folder"):
        candidates.append(config.games_dir(source["id"]) / f"{platform['folder']}.json")
    game_file = next((candidate for candidate in candidates if candidate.exists()), None)
    if not game_file:
        return []

    data = _read_json(game_file, [])
    if isinstance(data, dict) and "games" in data:
        data = data["games"]
    if not isinstance(data, list):
        return []

    result = []
    for entry in data:
        if isinstance(entry, (list, tuple)):
            if not entry:
                continue
            name = str(entry[0])
            url = entry[1] if len(entry) > 1 else ""
            size = entry[2] if len(entry) > 2 else ""
        elif isinstance(entry, dict):
            name = entry.get("game_name") or entry.get("name") or entry.get("title") or entry.get("game")
            url = entry.get("url") or entry.get("download") or entry.get("link") or entry.get("href") or ""
            size = entry.get("size") or entry.get("filesize") or entry.get("length") or ""
            if not name:
                continue
        else:
            name = str(entry)
            url = ""
            size = ""
        result.append({"name": name, "url": url, "size": str(size) if size else ""})
    return result


def _canonical_game_name(name: str) -> str:
    display_name = _display_game_name(name)
    normalized = re.sub(r"\s+", " ", display_name).strip().lower()
    return normalized


def _display_game_name(name: str) -> str:
    normalized = (name or "").replace("\\", "/")
    try:
        display = PurePosixPath(normalized).name
    except Exception:
        display = normalized.rsplit("/", 1)[-1]
    return display.strip()


def _display_platform_name(name: str) -> str:
    display = (name or "").strip()
    for suffix in SOURCE_SUFFIXES:
        display = re.sub(rf"\s+\({re.escape(suffix)}\)$", "", display)
    return display or name
