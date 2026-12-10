"""Files the web app is built from (DESIGN 9.2 7a): the pack's display part and the
OpenAPI document. Both are committed under web/; a test rebuilds them in memory and
fails when the committed copy differs (drift check).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine

from fanchive.api.app import create_app
from fanchive.packs import Pack, PackError
from fanchive.static import archive_schemas


def web_pack(pack: Pack) -> dict[str, Any]:
    """Display name, theme and profile; nothing else from the pack reaches the browser."""
    if pack.theme is None or pack.profile is None:
        raise PackError(f"pack {pack.pack!r}: the web app needs `theme:` and `profile:`")
    return {
        "pack": pack.pack,
        "display_name": pack.display_name,
        "theme": pack.theme.model_dump(),
        "profile": pack.profile.model_dump(),
    }


def openapi_document() -> dict[str, Any]:
    """The API's OpenAPI schema with no database: create_engine() does not connect,
    and building the schema runs no endpoint. Static mode's archive.json is added as
    components (DESIGN 11.2): no endpoint serves it, but the PWA reads it with the
    same generated types. A model the API already declares keeps FastAPI's version
    (it differs only in leaving out `default`; a test checks that)."""
    spec = create_app(create_engine("postgresql+psycopg://")).openapi()
    components = spec["components"]["schemas"]
    for name, schema in archive_schemas().items():
        components.setdefault(name, schema)
    return spec


def dumps(data: dict[str, Any]) -> str:
    """One stable text form, so the drift check compares like with like."""
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def write(path: Path, data: dict[str, Any]) -> None:
    """UTF-8 and LF on every OS (write_text would give CRLF on Windows)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(dumps(data).encode("utf-8"))
