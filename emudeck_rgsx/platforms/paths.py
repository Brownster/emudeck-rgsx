from __future__ import annotations

from pathlib import Path


def resolve_platform_destination(roms_root: Path, folder: str | None) -> Path:
    if (folder or "").strip().lower() == "bios":
        return roms_root.parent / "bios"
    return roms_root / (folder or "")

