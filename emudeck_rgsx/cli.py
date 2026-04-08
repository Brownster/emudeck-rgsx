from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from .server.app import run as run_server
from .sources.catalog import catalog_status, sync_catalog
from .storage import config


def _run(args: argparse.Namespace) -> int:
    run_server(args.host, args.port)
    return 0


def _sync(_: argparse.Namespace) -> int:
    result = sync_catalog()
    print(json.dumps(result, indent=2))
    return 0


def _doctor(_: argparse.Namespace) -> int:
    payload = {
        "config_root": str(config.config_root()),
        "data_root": str(config.data_root()),
        "settings_file": str(config.settings_file()),
        "sources_file": str(config.sources_file()),
        "queue_file": str(config.queue_file()),
        "history_file": str(config.history_file()),
        "catalog_status": catalog_status(),
    }
    print(json.dumps(payload, indent=2))
    return 0


def _update(args: argparse.Namespace) -> int:
    install_url = (
        f"https://raw.githubusercontent.com/{args.repo}/{args.ref}/install.sh"
    )
    with tempfile.TemporaryDirectory(prefix="emudeck-rgsx-update-") as tmp:
        installer_path = Path(tmp) / "install.sh"
        urllib.request.urlretrieve(install_url, installer_path)
        subprocess.run(["bash", str(installer_path)], check=True)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="emudeck-rgsx")
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="Run the local web app")
    run_parser.add_argument("--host", default="127.0.0.1")
    run_parser.add_argument("--port", type=int, default=5000)
    run_parser.set_defaults(func=_run)

    sync_parser = sub.add_parser("sync", help="Sync the default catalog source")
    sync_parser.set_defaults(func=_sync)

    doctor_parser = sub.add_parser("doctor", help="Print local app diagnostics")
    doctor_parser.set_defaults(func=_doctor)

    update_parser = sub.add_parser("update", help="Re-run the installer from GitHub")
    update_parser.add_argument("--repo", default="Brownster/emudeck-rgsx")
    update_parser.add_argument("--ref", default="main")
    update_parser.set_defaults(func=_update)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())

