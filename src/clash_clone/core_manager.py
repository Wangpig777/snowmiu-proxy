"""Locate and supervise the Mihomo / Clash.Meta core process.

The core binary is NOT bundled and never downloaded by this app; the user
places the official build into ``core/`` next to the app (see README).
Without a core the UI still works for subscription import / node browsing.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .storage import app_install_dir

CORE_CANDIDATES = (
    "mihomo.exe", "clash-meta.exe", "clash.exe",
    "mihomo", "clash-meta", "clash",
)


def find_core(explicit_path: str = "", extra_dirs: list[Path] | None = None) -> Path | None:
    if explicit_path:
        candidate = Path(explicit_path).expanduser()
        if candidate.is_file():
            return candidate
    search_dirs = [app_install_dir() / "core", app_install_dir()]
    if extra_dirs:
        search_dirs = list(extra_dirs) + search_dirs
    for directory in search_dirs:
        for name in CORE_CANDIDATES:
            candidate = directory / name
            if candidate.is_file():
                return candidate
    return None


class CoreManager:
    def __init__(self) -> None:
        self.process: subprocess.Popen | None = None
        self.core_path: Path | None = None

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def start(self, core_path: Path, runtime_dir: Path, config_file: Path) -> subprocess.Popen:
        if self.running:
            return self.process  # type: ignore[return-value]
        runtime_dir.mkdir(parents=True, exist_ok=True)
        kwargs: dict = {
            "cwd": str(runtime_dir),
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
        }
        if sys.platform.startswith("win"):
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.process = subprocess.Popen(
            [str(core_path), "-d", str(runtime_dir), "-f", str(config_file)], **kwargs)
        self.core_path = core_path
        return self.process

    def stop(self, timeout: float = 5.0) -> None:
        if not self.process:
            return
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self.process.kill()
                try:
                    self.process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    pass
        self.process = None

    def exit_code(self) -> int | None:
        return self.process.poll() if self.process else None
