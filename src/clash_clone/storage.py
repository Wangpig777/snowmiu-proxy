"""Local settings + data-directory layout.

Everything user-specific (subscription URL, node secrets inside the saved
profile YAML, controller secret) lives only under the per-user data dir:
``%APPDATA%/AuroraProxy`` on Windows, ``~/.local/share/AuroraProxy`` else.
``CLASH_CLONE_DATA_DIR`` overrides it (used by tests / screenshots).
The folder keeps its pre-rename name (AuroraProxy) so existing settings
survive the rename to 雪缪代理 SnowMiu.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path


def default_data_dir() -> Path:
    override = os.environ.get("CLASH_CLONE_DATA_DIR")
    if override:
        return Path(override)
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "AuroraProxy"
    return Path.home() / ".local" / "share" / "AuroraProxy"


def app_install_dir() -> Path:
    """Directory the app runs from (exe dir when frozen, project root in dev)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # src/clash_clone/storage.py -> project root is three levels up
    return Path(__file__).resolve().parents[2]


@dataclass
class Settings:
    mixed_port: int = 7897  # same default as Clash Verge Rev
    controller_port: int = 9090
    controller_secret: str = ""
    mode: str = "rule"  # rule | global | direct
    core_path: str = ""  # empty = auto-detect under core/
    subscription_url: str = ""
    selected_group: str = ""
    selected_node: str = ""
    system_proxy_enabled: bool = False
    previous_system_proxy: dict = field(default_factory=dict)
    autostart: bool = False  # persisted; Windows Run-key wiring is TODO
    allow_lan: bool = False
    # v0.2 Clash Verge Rev replica settings
    tun_enabled: bool = False  # writes tun.enable into runtime config
    theme_mode: str = "skillmanager"  # skillmanager | light | dark
    silent_start: bool = False
    ipv6: bool = True
    unified_delay: bool = True
    dns_override: bool = False
    log_level: str = "info"  # debug | info | warning | error | silent
    language: str = "中文"
    tray_click: str = "显示主窗口"
    env_type: str = "PowerShell"
    start_page: str = "首页"
    subscription_name: str = ""
    subscription_updated_at: int = 0  # unix ts of last import/refresh
    # Set once data/default-subscription.txt was auto-imported, so a later
    # manual delete/edit is respected and the seed never re-imports itself.
    builtin_subscription_imported: bool = False


class Storage:
    def __init__(self, data_dir: Path | None = None):
        self.data_dir = (data_dir or default_data_dir()).expanduser().resolve()
        self.profiles_dir = self.data_dir / "profiles"
        self.runtime_dir = self.data_dir / "runtime"
        for path in (self.data_dir, self.profiles_dir, self.runtime_dir):
            path.mkdir(parents=True, exist_ok=True)
        self.settings_file = self.data_dir / "settings.json"
        self.profile_file = self.profiles_dir / "subscription.yaml"
        self.profile_meta_file = self.profiles_dir / "subscription.meta.json"
        self.runtime_config = self.runtime_dir / "config.yaml"

    # -- settings ---------------------------------------------------------
    def load_settings(self) -> Settings:
        if not self.settings_file.exists():
            return Settings()
        try:
            raw = json.loads(self.settings_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return Settings()
        known = {f for f in Settings.__dataclass_fields__}  # type: ignore[attr-defined]
        return Settings(**{k: v for k, v in raw.items() if k in known})

    def save_settings(self, settings: Settings) -> None:
        self._write_private(self.settings_file,
                            json.dumps(asdict(settings), ensure_ascii=False, indent=2))

    # -- subscription profile ---------------------------------------------
    def save_profile(self, yaml_text: str, meta: dict) -> None:
        self._write_private(self.profile_file, yaml_text)
        self._write_private(self.profile_meta_file,
                            json.dumps(meta, ensure_ascii=False, indent=2))

    def load_profile_text(self) -> str | None:
        if not self.profile_file.exists():
            return None
        return self.profile_file.read_text(encoding="utf-8", errors="replace")

    def load_profile_meta(self) -> dict:
        if not self.profile_meta_file.exists():
            return {}
        try:
            return json.loads(self.profile_meta_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    @staticmethod
    def _write_private(path: Path, text: str) -> None:
        path.write_text(text, encoding="utf-8")
        if os.name != "nt":
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
