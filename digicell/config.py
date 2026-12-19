"""DigiCell settings with read-only compatibility for existing deployments."""
from __future__ import annotations

import os

LEGACY_ADMIN_TOKEN = "NEBZ_ADMIN_TOKEN"


def openai_key_configured():
    """Reject malformed settings locally. Only the provider can verify credentials."""
    value = os.getenv("OPENAI_API_KEY", "").strip()
    return (len(value) >= 12 and value.isascii() and value.isprintable()
            and " " not in value and len(set(value)) > 1)


def legacy_name(name: str) -> str | None:
    if name == "DIGICELL_ADMIN_TOKEN":
        return LEGACY_ADMIN_TOKEN
    if name.startswith("DIGICELL_"):
        return "AYDIN_" + name.removeprefix("DIGICELL_")
    return None


def get(name: str, default=None):
    # An explicit new value, including empty, always wins. Empty disables a
    # feature; it must never silently reactivate an old privileged setting.
    if name in os.environ:
        return os.environ[name]
    old = legacy_name(name)
    return os.environ.get(old, default) if old else default


def environment(source):
    """Pass only canonical project settings to child processes."""
    result = dict(source)
    for name, value in source.items():
        new = ("DIGICELL_" + name.removeprefix("AYDIN_")) if name.startswith("AYDIN_") else (
            "DIGICELL_ADMIN_TOKEN" if name == LEGACY_ADMIN_TOKEN else None
        )
        if new:
            result.setdefault(new, value)
            result.pop(name, None)
    return result

