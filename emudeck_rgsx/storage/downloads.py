from __future__ import annotations

import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests

from . import config


NONTERMINAL_STATUSES = {"queued", "downloading"}


class DownloadManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        config.ensure_directories()
        self._queue = self._load(config.queue_file())
        self._history = self._load(config.history_file())
        self._recover_interrupted_queue()

    def _load(self, path: Path) -> list[dict]:
        data = config._read_json(path, [])
        return data if isinstance(data, list) else []

    def _save(self) -> None:
        config._write_json(config.queue_file(), self._queue)
        config._write_json(config.history_file(), self._history)

    def _recover_interrupted_queue(self) -> None:
        recovered = []
        now = time.time()
        for task in self._queue:
            if task.get("status") in NONTERMINAL_STATUSES:
                updated = dict(task)
                updated["status"] = "failed"
                updated["finished_at"] = now
                updated["error"] = "Interrupted before completion"
                recovered.append(updated)
            else:
                recovered.append(task)
        self._history.extend(recovered)
        self._queue = []
        self._save()

    def snapshot(self) -> list[dict]:
        with self._lock:
            items = [*self._queue, *self._history]
            return sorted(items, key=lambda item: item["created_at"], reverse=True)

    def start(
        self,
        platform_name: str,
        game_name: str,
        url: str,
        destination_dir: Path,
        source_id: str | None = None,
        source_name: str | None = None,
    ) -> dict:
        task_id = f"dl-{int(time.time() * 1000)}"
        destination_dir.mkdir(parents=True, exist_ok=True)
        parsed = urlparse(url)
        filename = Path(unquote(parsed.path)).name or game_name
        if "." not in filename and "." in game_name:
            filename = game_name
        destination_path = destination_dir / filename
        task = {
            "id": task_id,
            "platform_name": platform_name,
            "game_name": game_name,
            "url": url,
            "source_id": source_id or "",
            "source_name": source_name or "",
            "destination_dir": str(destination_dir),
            "destination_path": str(destination_path),
            "status": "queued",
            "progress": 0.0,
            "downloaded_bytes": 0,
            "total_bytes": 0,
            "error": "",
            "created_at": time.time(),
            "started_at": None,
            "finished_at": None,
        }
        with self._lock:
            self._queue.append(task)
            self._save()
        thread = threading.Thread(target=self._run, args=(task_id, destination_path), daemon=True)
        thread.start()
        return task

    def _get_queue_task(self, task_id: str) -> dict | None:
        for task in self._queue:
            if task["id"] == task_id:
                return task
        return None

    def _update(self, task_id: str, **changes) -> None:
        with self._lock:
            task = self._get_queue_task(task_id)
            if task is None:
                return
            task.update(changes)
            self._save()

    def _finalize(self, task_id: str, **changes) -> None:
        with self._lock:
            task = self._get_queue_task(task_id)
            if task is None:
                return
            task.update(changes)
            self._queue = [item for item in self._queue if item["id"] != task_id]
            self._history.append(task)
            self._save()

    def _run(self, task_id: str, destination_path: Path) -> None:
        with self._lock:
            task = self._get_queue_task(task_id)
            if task is None:
                return
            task["status"] = "downloading"
            task["started_at"] = time.time()
            self._save()

        try:
            task = self._get_queue_task(task_id)
            if task is None:
                return
            with requests.get(task["url"], stream=True, timeout=120) as response:
                response.raise_for_status()
                total = int(response.headers.get("content-length") or 0)
                self._update(task_id, total_bytes=total)
                downloaded = 0
                with destination_path.open("wb") as handle:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if not chunk:
                            continue
                        handle.write(chunk)
                        downloaded += len(chunk)
                        progress = (downloaded / total * 100.0) if total else 0.0
                        self._update(
                            task_id,
                            downloaded_bytes=downloaded,
                            progress=progress,
                        )
            self._finalize(
                task_id,
                status="completed",
                progress=100.0,
                finished_at=time.time(),
            )
        except Exception as exc:
            self._finalize(
                task_id,
                status="failed",
                error=str(exc),
                finished_at=time.time(),
            )


download_manager = DownloadManager()
