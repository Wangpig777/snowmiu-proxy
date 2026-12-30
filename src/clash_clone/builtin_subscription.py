"""Built-in (personal-package) subscription seeding.

A personal build may ship ``data/default-subscription.txt`` next to the
exe (project root in dev mode) containing one subscription URL.  On first
start -- only when there is no subscription record yet -- the app imports
that URL through the normal subscription flow and stores it in the local
settings like a manually imported one.

The file is never part of the public source tree / CI build: public
packages ship an empty ``data/`` folder with a README instead.  A personal
package containing a real link (it carries a secret token) must not be
shared or committed.

File format: plain text, one URL.  Blank lines and ``#`` comment lines are
ignored; the first remaining line is the URL.  Only http(s) URLs count.
``CLASH_CLONE_BUILTIN_SUB_FILE`` overrides the path (tests / packaging).
"""
from __future__ import annotations

import os
from pathlib import Path

from .storage import Settings, Storage, app_install_dir
from .subscription import mask_url

BUILTIN_SUB_RELATIVE = Path("data") / "default-subscription.txt"
ENV_OVERRIDE = "CLASH_CLONE_BUILTIN_SUB_FILE"


def builtin_subscription_path(install_dir: Path | None = None) -> Path:
    """Where the built-in subscription file is looked for."""
    if install_dir is not None:
        return install_dir / BUILTIN_SUB_RELATIVE
    override = os.environ.get(ENV_OVERRIDE)
    if override:
        return Path(override)
    return app_install_dir() / BUILTIN_SUB_RELATIVE


def read_builtin_subscription_url(path: Path | None = None) -> str | None:
    """Return the URL from the built-in file, or None.

    Missing file, empty file, comments only, unreadable file and
    non-http(s) content all return None -- startup then behaves exactly
    as it did before this feature existed.
    """
    target = path or builtin_subscription_path()
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in text.splitlines():
        candidate = line.strip().strip("\ufeff")
        if not candidate or candidate.startswith("#"):
            continue
        if candidate.lower().startswith(("http://", "https://")):
            return candidate
        return None  # first content line is not a URL: treat as no seed
    return None


def has_existing_subscription(storage: Storage, settings: Settings) -> bool:
    """True when a subscription record already exists locally.

    Either a saved subscription URL or a saved profile counts, so a
    manually imported / edited subscription is never overwritten.
    """
    if settings.subscription_url.strip():
        return True
    profile = storage.load_profile_text()
    return bool(profile and profile.strip())


def pending_builtin_subscription(
        storage: Storage, settings: Settings,
        path: Path | None = None) -> str | None:
    """URL to auto-import on this start, or None when nothing to do.

    Returns None when the built-in subscription was already imported once
    (so deleting it later is respected), when any subscription record
    exists, or when the seed file is missing/empty/invalid.
    """
    if settings.builtin_subscription_imported:
        return None
    if has_existing_subscription(storage, settings):
        return None
    return read_builtin_subscription_url(path)


def describe_builtin_subscription(url: str) -> str:
    """Log-safe description (masked; never contains the token)."""
    return f"检测到内置订阅，正在自动导入：{mask_url(url)}"
