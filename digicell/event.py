"""Evaluation settings. Load them before importing the account client or ASGI app."""

from __future__ import annotations

import os

from . import config
import re
from urllib.parse import urlsplit

EVENT_HP_URL = "https://related-chair-salvaging.ngrok-free.dev"


def account_base(value: str | None = None) -> str:
    """An organizer-provided HTTPS origin, never a practice URL or a route."""
    if value is None:
        return EVENT_HP_URL
    try:
        url = urlsplit(value)
        if (
            re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]+)?/?", value)
            and url.hostname
            and url.hostname.rstrip(".") not in {"localhost", "127.0.0.1"}
            and url.port != 0
        ):
            return value.removesuffix("/")
    except ValueError:
        pass
    raise RuntimeError("HP_URL üçün təşkilatçıların verdiyi HTTPS baza ünvanını yazın.") from None


def main():
    import uvicorn

    os.environ["HP_URL"] = account_base(os.environ.get("HP_URL"))
    os.environ["DIGICELL_PRACTICE"] = "0"
    os.environ.setdefault("DIGICELL_STATE_DIR", config.get("DIGICELL_STATE_DIR", "/var/lib/aydin"))
    provider = config.get("DIGICELL_PROVIDER", "").strip().lower() or "openai"
    if provider != "openai":
        raise SystemExit("Yalnız OpenAI dəstəklənir. DIGICELL_PROVIDER=openai seçin.")
    if not os.getenv("OPENAI_API_KEY", "").strip():
        raise SystemExit("OpenAI rejimi üçün serverdə OPENAI_API_KEY təyin edin.")
    os.environ["DIGICELL_PROVIDER"] = provider
    os.environ.setdefault("DIGICELL_VECTOR_MODE", config.get("DIGICELL_VECTOR_MODE", "hybrid"))
    uvicorn.run(
        "digicell.api:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        workers=1,
        access_log=False,
    )


if __name__ == "__main__":
    main()
