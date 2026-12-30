"""Merge a subscription config with local settings into a runtime config.

The subscription provides proxies / proxy-groups / rules / dns.  Local
settings always win for ports, mode and the external controller so the UI
can reliably talk to the core.
"""
from __future__ import annotations

import copy
from typing import Any

import yaml

from .storage import Settings

VALID_MODES = ("rule", "global", "direct")
DEFAULT_GROUP = "节点选择"


def build_runtime_config(subscription: dict[str, Any] | None,
                         settings: Settings) -> dict[str, Any]:
    config: dict[str, Any] = copy.deepcopy(subscription) if subscription else {}

    proxies = [p for p in (config.get("proxies") or [])
               if isinstance(p, dict) and p.get("name")
               and str(p.get("server", "")) not in ("0.0.0.0", "")]
    config["proxies"] = proxies

    groups = [g for g in (config.get("proxy-groups") or [])
              if isinstance(g, dict) and g.get("name")]
    if proxies and not groups:
        groups = [{
            "name": DEFAULT_GROUP,
            "type": "select",
            "proxies": [p["name"] for p in proxies],
        }]
    known = {p["name"] for p in proxies} | {g["name"] for g in groups} | {
        "DIRECT", "REJECT", "GLOBAL", "PASS", "COMPATIBLE"}
    for group in groups:
        if isinstance(group.get("proxies"), list):
            group["proxies"] = [n for n in group["proxies"] if n in known]
    config["proxy-groups"] = groups

    if not config.get("rules"):
        target = groups[0]["name"] if groups else "DIRECT"
        config["rules"] = [f"MATCH,{target}"]

    mode = settings.mode if settings.mode in VALID_MODES else "rule"
    log_level = settings.log_level if settings.log_level in (
        "debug", "info", "warning", "error", "silent") else "info"
    config.update({
        "mixed-port": int(settings.mixed_port),
        "allow-lan": bool(settings.allow_lan),
        "bind-address": "127.0.0.1" if not settings.allow_lan else "*",
        "mode": mode,
        "log-level": log_level,
        "ipv6": bool(settings.ipv6),
        "unified-delay": bool(settings.unified_delay),
        "external-controller": f"127.0.0.1:{int(settings.controller_port)}",
    })
    # TUN （虚拟网卡）: written into config only. Actually taking over traffic
    # needs the core to run elevated / service mode on Windows; the UI says
    # so instead of pretending the switch alone made it effective.
    tun = dict(config.get("tun") or {})
    tun.update({
        "enable": bool(settings.tun_enabled),
        "stack": tun.get("stack") or "mixed",
        "auto-route": True,
        "auto-detect-interface": True,
        "dns-hijack": tun.get("dns-hijack") or ["any:53"],
    })
    config["tun"] = tun
    if settings.controller_secret:
        config["secret"] = settings.controller_secret
    else:
        config.pop("secret", None)
    # Ports from the subscription must not fight the local settings.
    for stale in ("port", "socks-port", "redir-port", "tproxy-port"):
        config.pop(stale, None)
    return config


def dump_config(config: dict[str, Any]) -> str:
    return yaml.safe_dump(config, allow_unicode=True, sort_keys=False)
