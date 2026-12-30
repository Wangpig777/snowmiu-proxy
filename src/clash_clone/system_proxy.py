"""Windows system-proxy toggle via the Internet Settings registry key.

Pure planning functions (``plan_enable`` / ``plan_restore``) are separated
from the actual registry writes so they can be unit-tested on any OS.
On non-Windows platforms every operation degrades to a clear message
instead of raising.
"""
from __future__ import annotations

import sys
from typing import Any

REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
PROXY_BYPASS = "<local>;localhost;127.*;10.*;172.16.*;172.17.*;172.18.*;172.19.*;" \
               "172.20.*;172.21.*;172.22.*;172.23.*;172.24.*;172.25.*;172.26.*;" \
               "172.27.*;172.28.*;172.29.*;172.30.*;172.31.*;192.168.*"


def is_windows() -> bool:
    return sys.platform.startswith("win")


def plan_enable(port: int, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    """Registry values to write when turning the system proxy on."""
    return {
        "ProxyEnable": 1,
        "ProxyServer": f"127.0.0.1:{int(port)}",
        "ProxyOverride": PROXY_BYPASS,
        "AutoConfigURL": None,  # None = delete value
    }


def plan_restore(previous: dict[str, Any] | None) -> dict[str, Any]:
    """Registry values that restore whatever was there before we enabled."""
    if not previous:
        return {"ProxyEnable": 0, "ProxyServer": None,
                "ProxyOverride": None, "AutoConfigURL": None}
    return {
        "ProxyEnable": int(previous.get("ProxyEnable") or 0),
        "ProxyServer": previous.get("ProxyServer"),
        "ProxyOverride": previous.get("ProxyOverride"),
        "AutoConfigURL": previous.get("AutoConfigURL"),
    }


def _read_current() -> dict[str, Any]:
    import winreg  # Windows only

    values: dict[str, Any] = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH) as key:
        for name in ("ProxyEnable", "ProxyServer", "ProxyOverride", "AutoConfigURL"):
            try:
                values[name] = winreg.QueryValueEx(key, name)[0]
            except FileNotFoundError:
                values[name] = None
    return values


def _apply(plan: dict[str, Any]) -> None:
    import winreg  # Windows only

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0,
                        winreg.KEY_SET_VALUE) as key:
        for name, value in plan.items():
            if value is None:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
            elif isinstance(value, int):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            else:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, str(value))
    _refresh()


def _refresh() -> None:
    """Tell WinINet the settings changed so Edge/Chrome pick them up."""
    try:
        import ctypes

        internet_set_option = ctypes.windll.wininet.InternetSetOptionW  # type: ignore[attr-defined]
        internet_set_option(0, 39, 0, 0)  # INTERNET_OPTION_SETTINGS_CHANGED
        internet_set_option(0, 37, 0, 0)  # INTERNET_OPTION_REFRESH
    except Exception:
        pass  # registry is already written; refresh is best-effort


def enable(port: int) -> tuple[bool, str, dict[str, Any]]:
    """Turn system proxy on. Returns (ok, message, previous_values)."""
    if not is_windows():
        return False, "当前不是 Windows，系统代理开关不可用（已安全跳过）。", {}
    try:
        previous = _read_current()
        _apply(plan_enable(port, previous))
        return True, f"系统代理已开启：127.0.0.1:{port}", previous
    except OSError as exc:
        return False, f"写入系统代理注册表失败：{exc}", {}


def disable(previous: dict[str, Any] | None = None) -> tuple[bool, str]:
    if not is_windows():
        return False, "当前不是 Windows，系统代理开关不可用（已安全跳过）。"
    try:
        _apply(plan_restore(previous))
        return True, "系统代理已关闭并恢复原设置。"
    except OSError as exc:
        return False, f"恢复系统代理注册表失败：{exc}"


def current_state() -> dict[str, Any]:
    if not is_windows():
        return {"supported": False, "ProxyEnable": 0, "ProxyServer": None}
    try:
        state = _read_current()
        state["supported"] = True
        return state
    except OSError:
        return {"supported": True, "ProxyEnable": 0, "ProxyServer": None}
