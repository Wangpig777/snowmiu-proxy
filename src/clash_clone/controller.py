"""Client for the Mihomo / Clash.Meta external-controller REST API.

Docs: https://wiki.metacubex.one/api/
Only stdlib urllib is used, and every call creates its own request so the
client is safe to call from worker threads (pyside6_desktop rule 10 spirit:
no shared session object).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class ControllerError(Exception):
    pass


class MihomoClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 9090,
                 secret: str = "", timeout: float = 5.0):
        self.base = f"http://{host}:{int(port)}"
        self.secret = secret
        self.timeout = timeout

    # -- plumbing ---------------------------------------------------------
    def _request(self, method: str, path: str, payload: dict | None = None,
                 timeout: float | None = None) -> Any:
        url = self.base + path
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Content-Type", "application/json")
        if self.secret:
            request.add_header("Authorization", f"Bearer {self.secret}")
        try:
            with urllib.request.urlopen(request, timeout=timeout or self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
            raise ControllerError(f"核心接口 {method} {path} 返回 {exc.code}：{detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ControllerError(f"连不上核心控制接口 {self.base}：{exc}") from exc
        if not body.strip():
            return None
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return body

    @staticmethod
    def _q(name: str) -> str:
        return urllib.parse.quote(name, safe="")

    # -- API --------------------------------------------------------------
    def version(self) -> dict:
        return self._request("GET", "/version") or {}

    def is_alive(self) -> bool:
        try:
            return bool(self.version())
        except ControllerError:
            return False

    def get_configs(self) -> dict:
        return self._request("GET", "/configs") or {}

    def set_mode(self, mode: str) -> None:
        if mode not in ("rule", "global", "direct"):
            raise ControllerError(f"未知模式：{mode}")
        self._request("PATCH", "/configs", {"mode": mode})

    def get_proxies(self) -> dict:
        data = self._request("GET", "/proxies") or {}
        return data.get("proxies", {}) if isinstance(data, dict) else {}

    def select_proxy(self, group: str, node: str) -> None:
        self._request("PUT", f"/proxies/{self._q(group)}", {"name": node})

    def proxy_delay(self, node: str, timeout_ms: int = 5000,
                    test_url: str = "https://www.gstatic.com/generate_204") -> int:
        query = urllib.parse.urlencode({"timeout": timeout_ms, "url": test_url})
        data = self._request("GET", f"/proxies/{self._q(node)}/delay?{query}",
                             timeout=timeout_ms / 1000 + 3)
        if isinstance(data, dict) and "delay" in data:
            return int(data["delay"])
        raise ControllerError(f"节点 {node} 测速无结果")

    def group_delay(self, group: str, timeout_ms: int = 5000,
                    test_url: str = "https://www.gstatic.com/generate_204") -> dict:
        query = urllib.parse.urlencode({"timeout": timeout_ms, "url": test_url})
        data = self._request("GET", f"/group/{self._q(group)}/delay?{query}",
                             timeout=timeout_ms / 1000 + 5)
        return data if isinstance(data, dict) else {}

    def get_connections(self) -> dict:
        return self._request("GET", "/connections") or {}

    def close_connection(self, conn_id: str) -> None:
        self._request("DELETE", f"/connections/{self._q(conn_id)}")

    def close_all_connections(self) -> None:
        self._request("DELETE", "/connections")

    def reload_config(self, config_path: str) -> None:
        self._request("PUT", "/configs?force=true", {"path": config_path})
