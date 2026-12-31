"""Locate and supervise the Mihomo / Clash.Meta core process.

The core binary is NOT bundled and never downloaded by this app; the user
places the official build into ``core/`` next to the app (see README).
Without a core the UI still works for subscription import / node browsing.
"""
from __future__ import annotations

import os
import socket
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


def port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """True when something already listens on host:port (e.g. Clash Verge
    holding the same mixed port 7897, which makes mihomo exit at once)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((host, int(port))) == 0


def diagnose_core_exit(lines: list[str], code: int,
                       mixed_port: int = 7897,
                       controller_port: int = 9090) -> str:
    """Turn raw mihomo output into a human reason + what to do."""
    text = "\n".join(lines[-30:]).lower()
    if "address already in use" in text or "bind:" in text or \
            "only one usage of each socket" in text:
        return (f"端口被占用：混合端口 {mixed_port} 或控制端口 "
                f"{controller_port} 已被其他程序使用（多半是 Clash Verge "
                "还开着）。请先退出 Clash Verge，或在设置里换一个混合"
                "端口，再启动核心。")
    if "yaml" in text or "unmarshal" in text or "parse" in text:
        return "核心配置解析失败：订阅内容可能损坏，请重新导入订阅后再启动核心。"
    if "permission" in text or "access is denied" in text:
        return "核心无权限启动（可能被杀毒软件拦截）：请放行 mihomo.exe 后重试。"
    tail = lines[-1].strip() if lines else ""
    return (f"核心进程已退出（退出码 {code}）"
            + (f"：{tail}" if tail else "，请到日志页查看 [core] 输出。"))
