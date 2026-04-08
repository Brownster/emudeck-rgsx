from __future__ import annotations

import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from ..sources import catalog
from ..storage import config
from ..storage.downloads import download_manager


STATIC_ROOT = config.package_root() / "static"


class AppHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, path: Path, download_name: str | None = None) -> None:
        mime_type, _ = mimetypes.guess_type(str(path))
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime_type or "application/octet-stream")
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _serve_static(self, request_path: str) -> None:
        relative = request_path.lstrip("/") or "index.html"
        path = (STATIC_ROOT / relative).resolve()
        if not str(path).startswith(str(STATIC_ROOT.resolve())) or not path.is_file():
            self.send_error(404)
            return
        self._send_file(path)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            self._serve_static("index.html")
            return
        if path.startswith("/static/"):
            self._serve_static(path.replace("/static/", "", 1))
            return
        if path == "/manifest.webmanifest":
            self._serve_static("manifest.webmanifest")
            return
        if path == "/sw.js":
            self._serve_static("sw.js")
            return

        if path == "/api/health":
            self._send_json({"success": True})
            return
        if path == "/api/catalog/status":
            self._send_json({"success": True, **catalog.catalog_status()})
            return
        if path == "/api/sources":
            self._send_json({"success": True, "sources": config.load_sources()})
            return
        if path == "/api/storage-targets":
            self._send_json({"success": True, **catalog.list_storage_targets()})
            return
        if path == "/api/platforms":
            self._send_json({"success": True, "platforms": catalog.load_platforms()})
            return
        if path.startswith("/api/games/"):
            platform_id = unquote(path.split("/api/games/", 1)[1])
            self._send_json({"success": True, "games": catalog.load_games(platform_id)})
            return
        if path == "/api/settings":
            self._send_json(
                {
                    "success": True,
                    "settings": config.load_settings(),
                    "storage_targets": catalog.list_storage_targets(),
                }
            )
            return
        if path == "/api/downloads":
            self._send_json({"success": True, "downloads": download_manager.snapshot()})
            return
        if path == "/api/browse-directories":
            current_path = parse_qs(parsed.query).get("path", [""])[0]
            include_files = parse_qs(parsed.query).get("include_files", ["0"])[0] == "1"
            self._send_json({"success": True, **browse_directories(current_path, include_files=include_files)})
            return
        if path.startswith("/api/source-files/"):
            remainder = path.split("/api/source-files/", 1)[1]
            parts = [unquote(part) for part in remainder.split("/") if part]
            if len(parts) == 2 and parts[1] == "systems_list.json":
                file_path = catalog.systems_catalog_file(parts[0])
                if file_path:
                    self._send_file(file_path, download_name=f"{parts[0]}-systems_list.json")
                    return
            if len(parts) == 3 and parts[1] == "games":
                platform_id = parts[2]
                if platform_id.endswith(".json"):
                    platform_id = platform_id[:-5]
                file_path = catalog.game_catalog_file(parts[0], platform_id)
                if file_path:
                    self._send_file(file_path, download_name=f"{parts[0]}-{platform_id}.json")
                    return
            self.send_error(404)
            return
        if path.startswith("/api/images/"):
            parts = path.split("/api/images/", 1)[1].split("/", 1)
            if len(parts) != 2:
                self.send_error(404)
                return
            source_id, image_name = unquote(parts[0]), unquote(parts[1])
            image_path = catalog.image_path(source_id, image_name)
            if image_path and image_path.is_file():
                self._send_file(image_path)
                return
            self.send_error(404)
            return

        self.send_error(404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8"))

        if parsed.path == "/api/catalog/sync":
            try:
                result = catalog.sync_catalog(data.get("catalog_url"), data.get("source_id"))
                self._send_json({"success": True, **result})
            except Exception as exc:
                self._send_json({"success": False, "error": str(exc)}, status=500)
            return

        if parsed.path == "/api/sources":
            source = data.get("source") or {}
            sources = config.upsert_source(source)
            self._send_json({"success": True, "sources": sources})
            return

        if parsed.path == "/api/sources/delete":
            source_id = data.get("source_id")
            if not source_id:
                self._send_json({"success": False, "error": "source_id is required"}, status=400)
                return
            sources = config.delete_source(source_id)
            self._send_json({"success": True, "sources": sources})
            return

        if parsed.path == "/api/settings":
            settings = config.save_settings(data.get("settings") or {})
            self._send_json({"success": True, "settings": settings})
            return

        if parsed.path == "/api/download":
            platform_id = data.get("platform_id") or data.get("platform_name")
            variant = data.get("variant") or {}
            game_name = data.get("game_name") or variant.get("display_name") or variant.get("raw_name")
            url = data.get("url") or variant.get("url")
            roms_root = data.get("roms_root")
            if not platform_id or not game_name or not url:
                self._send_json(
                    {
                        "success": False,
                        "error": "platform_id, game_name, and url are required",
                    },
                    status=400,
                )
                return
            destination_dir = catalog.resolve_destination(platform_id, roms_root)
            task = download_manager.start(
                platform_id,
                game_name,
                url,
                destination_dir,
                source_id=variant.get("source_id"),
                source_name=variant.get("source_name"),
            )
            self._send_json({"success": True, "download": task})
            return

        self.send_error(404)


def browse_directories(current_path: str, include_files: bool = False) -> dict:
    root = Path(current_path).expanduser().resolve() if current_path else Path("/")
    directories = []
    files = []
    try:
        for entry in sorted(root.iterdir(), key=lambda item: item.name.lower()):
            if entry.is_dir():
                directories.append({"name": entry.name, "path": str(entry)})
            elif include_files and entry.is_file() and entry.suffix.lower() == ".zip":
                files.append({"name": entry.name, "path": str(entry), "kind": "file"})
    except Exception:
        directories = []
        files = []
    parent = str(root.parent) if str(root) != "/" else ""
    return {
        "current_path": str(root),
        "parent_path": parent,
        "directories": directories,
        "files": files,
    }


def run(host: str, port: int) -> None:
    config.ensure_directories()
    httpd = HTTPServer((host, port), AppHandler)
    print(f"EmuDeck RGSX running on http://{host}:{port}", flush=True)
    httpd.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    run(args.host, args.port)


if __name__ == "__main__":
    main()
