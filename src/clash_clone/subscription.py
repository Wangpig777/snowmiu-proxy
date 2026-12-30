"""Subscription fetching / parsing.

Supports Clash / Mihomo YAML subscriptions.  Base64 node-list subscriptions
(vmess://, vless://, ss:// ... lines) are detected and reported clearly
instead of being silently mis-parsed; converting those is out of scope for
v0.1 because the target core consumes YAML natively.

Subscription URLs usually carry a secret token, so anything that might end
up in a log goes through :func:`mask_url` first.
"""
from __future__ import annotations

import base64
import binascii
import re
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlsplit, urlunsplit

import yaml

USER_AGENT = "clash.meta/1.0 SnowMiu/0.2.1"
_NODE_SCHEMES = ("vmess://", "vless://", "trojan://", "ss://", "ssr://",
                 "hysteria2://", "hy2://", "tuic://")


class SubscriptionError(Exception):
    """Raised when a subscription cannot be fetched or understood."""


@dataclass
class SubscriptionInfo:
    """Parsed subscription: raw config plus display metadata."""

    config: dict[str, Any]
    proxies: list[dict[str, Any]] = field(default_factory=list)
    groups: list[dict[str, Any]] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    upload: int = 0
    download: int = 0
    total: int = 0
    expire: int = 0  # unix timestamp, 0 = unknown
    source_url_masked: str = ""

    @property
    def used(self) -> int:
        return self.upload + self.download

    @property
    def expire_text(self) -> str:
        if not self.expire:
            return "未知"
        return datetime.fromtimestamp(self.expire, tz=timezone.utc).astimezone().strftime("%Y-%m-%d")


def mask_url(url: str) -> str:
    """Mask query values and long path segments so a URL is safe to log."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "***"
    if not parts.netloc:
        return "***"
    path_segments = []
    for seg in parts.path.split("/"):
        if len(seg) > 12:
            seg = seg[:4] + "***" + seg[-2:]
        path_segments.append(seg)
    query = "&".join(f"{k}=***" for k, _ in parse_qsl(parts.query)) if parts.query else ""
    return urlunsplit((parts.scheme, parts.netloc, "/".join(path_segments), query, ""))


def parse_userinfo_header(header: str | None) -> dict[str, int]:
    """Parse the ``subscription-userinfo`` response header.

    Example: ``upload=123; download=456; total=107374182400; expire=1893456000``
    """
    result = {"upload": 0, "download": 0, "total": 0, "expire": 0}
    if not header:
        return result
    for chunk in header.split(";"):
        if "=" not in chunk:
            continue
        key, _, value = chunk.partition("=")
        key = key.strip().lower()
        if key in result:
            try:
                result[key] = int(float(value.strip()))
            except ValueError:
                pass
    return result


def _try_base64_decode(text: str) -> str | None:
    compact = re.sub(r"\s+", "", text)
    if len(compact) < 16 or not re.fullmatch(r"[A-Za-z0-9+/=_-]+", compact):
        return None
    padded = compact + "=" * (-len(compact) % 4)
    try:
        decoded = base64.b64decode(padded, validate=False)
        return decoded.decode("utf-8", errors="strict")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None


def detect_format(body: str) -> str:
    """Return 'yaml', 'base64-nodes', 'node-links' or 'unknown'."""
    stripped = body.strip()
    if not stripped:
        return "unknown"
    if any(stripped.startswith(s) for s in _NODE_SCHEMES):
        return "node-links"
    # YAML subscriptions contain top-level keys such as proxies:/proxy-groups:
    if re.search(r"(?m)^(proxies|proxy-groups|port|mixed-port|rules)\s*:", stripped):
        return "yaml"
    decoded = _try_base64_decode(stripped)
    if decoded and any(s in decoded for s in _NODE_SCHEMES):
        return "base64-nodes"
    if decoded and re.search(r"(?m)^(proxies|proxy-groups)\s*:", decoded):
        return "yaml"
    return "unknown"


def parse_subscription(body: str, userinfo_header: str | None = None,
                       source_url: str = "") -> SubscriptionInfo:
    """Parse a subscription body into :class:`SubscriptionInfo`.

    Raises :class:`SubscriptionError` with a user-facing Chinese message.
    """
    fmt = detect_format(body)
    text = body
    if fmt in ("base64-nodes", "node-links"):
        count = 0
        decoded = _try_base64_decode(body.strip()) if fmt == "base64-nodes" else body
        if decoded:
            count = sum(1 for line in decoded.splitlines()
                        if any(line.strip().startswith(s) for s in _NODE_SCHEMES))
        raise SubscriptionError(
            f"识别到这是 base64/节点链接格式订阅（约 {count} 个节点），"
            "当前版本只支持 Clash YAML 订阅。请在机场面板把订阅类型切换为 "
            "Clash / Mihomo / Clash.Meta 后重新复制链接导入。"
        )
    if fmt == "unknown":
        # Last resort: maybe it is YAML without the usual top-level keys.
        try:
            data = yaml.safe_load(body)
        except yaml.YAMLError:
            data = None
        if not isinstance(data, dict) or "proxies" not in data:
            raise SubscriptionError("无法识别订阅内容：既不是 Clash YAML，也不是节点列表。")
        text = body
    else:
        decoded = _try_base64_decode(body.strip())
        if decoded and "proxies" in decoded and "proxies" not in body:
            text = decoded

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise SubscriptionError(f"订阅 YAML 解析失败：{exc}") from exc
    if not isinstance(data, dict):
        raise SubscriptionError("订阅内容不是有效的 Clash 配置（顶层应为映射）。")

    proxies = [p for p in (data.get("proxies") or []) if isinstance(p, dict) and p.get("name")]
    # Drop placeholder nodes some providers inject (0.0.0.0 / 127.0.0.1 info rows
    # are kept only if they look like real proxies with a port).
    proxies = [p for p in proxies if str(p.get("server", "")) not in ("0.0.0.0", "")]
    if not proxies:
        raise SubscriptionError("订阅里没有可用节点（proxies 为空）。")
    groups = [g for g in (data.get("proxy-groups") or []) if isinstance(g, dict) and g.get("name")]

    info = parse_userinfo_header(userinfo_header)
    return SubscriptionInfo(
        config=data,
        proxies=proxies,
        groups=groups,
        rules=extract_rules(data),
        upload=info["upload"],
        download=info["download"],
        total=info["total"],
        expire=info["expire"],
        source_url_masked=mask_url(source_url) if source_url else "",
    )


def extract_rules(config: dict[str, Any] | None) -> list[str]:
    """Rule strings from a Clash config dict, in matching order."""
    if not isinstance(config, dict):
        return []
    return [str(r).strip() for r in (config.get("rules") or [])
            if isinstance(r, (str, int)) and str(r).strip()]


def split_rule(rule: str) -> tuple[str, str, str]:
    """Split 'DOMAIN-SUFFIX,example.com,DIRECT' -> (type, payload, policy).

    MATCH has no payload; options like no-resolve stay attached to policy
    text is stripped. Unknown shapes degrade to (rule, '', '').
    """
    parts = [p.strip() for p in str(rule).split(",")]
    if not parts or not parts[0]:
        return ("", "", "")
    rule_type = parts[0].upper()
    if rule_type == "MATCH":
        return (rule_type, "", parts[1] if len(parts) > 1 else "")
    if len(parts) >= 3:
        return (rule_type, parts[1], parts[2])
    if len(parts) == 2:
        return (rule_type, parts[1], "")
    return (rule_type, "", "")


def fetch_subscription(url: str, timeout: float = 25.0) -> tuple[str, str | None]:
    """Download a subscription. Returns (body, subscription-userinfo header)."""
    if not url.lower().startswith(("http://", "https://")):
        raise SubscriptionError("订阅链接必须以 http:// 或 https:// 开头。")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            return body, response.headers.get("subscription-userinfo")
    except Exception as exc:  # network errors vary; surface one clear message
        raise SubscriptionError(f"拉取订阅失败（{mask_url(url)}）：{exc}") from exc


def human_bytes(num: int | float) -> str:
    value = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(value) < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} TB"
