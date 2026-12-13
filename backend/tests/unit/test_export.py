"""Files the web app is built from (DESIGN 9.2 7a): the committed copies must equal
what the code makes now (drift check), and the pack export carries display data only."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from fanchive.api.app import create_app
from fanchive.cli import main
from fanchive.export import dumps, openapi_document, web_pack, write
from fanchive.packs import PackError, load_pack
from fanchive.search.query import SearchQuery
from fanchive.static import ARCHIVE_VERSION, Archive, archive_schemas, shanghai_year

NAME = chr(0x5389) + chr(0x5A1C)  # the idol's name, built so the source stays ASCII
ROOT = Path(__file__).resolve().parents[3]
PACK = ROOT / "packs" / "lina.yaml"
COMMITTED = {
    "pack": ROOT / "web" / "src" / "generated" / "pack.json",
    "openapi": ROOT / "web" / "openapi.json",
}
REGENERATE = {
    "pack": "fanchive export-web --pack ../packs/lina.yaml --out ../web/src/generated/pack.json",
    "openapi": "fanchive openapi --out ../web/openapi.json",
}


def made_now(name: str) -> str:
    return dumps(web_pack(load_pack(PACK)) if name == "pack" else openapi_document())


@pytest.mark.parametrize("name", sorted(COMMITTED))
def test_committed_file_equals_what_the_code_makes(name):
    committed = COMMITTED[name].read_bytes().decode("utf-8")
    assert committed == made_now(name), f"stale {COMMITTED[name]}; run: {REGENERATE[name]}"


def test_the_pack_export_carries_no_crawl_config():
    pack = load_pack(PACK)
    data = web_pack(pack)
    assert set(data) == {"pack", "display_name", "theme", "profile"}
    text = dumps(data)
    for cfg in pack.sources:  # derived: no source of the pack reaches the browser
        assert cfg.key not in text


def test_a_pack_without_a_theme_is_refused(tmp_path):
    source = PACK.read_text(encoding="utf-8")
    start, end = source.index("theme:\n"), source.index("# The project is about")
    path = tmp_path / "pack.yaml"
    path.write_text(source[:start] + source[end:], encoding="utf-8")
    with pytest.raises(PackError, match="needs `theme:` and `profile:`"):
        web_pack(load_pack(path))
    assert main(["export-web", "--pack", str(path), "--out", str(tmp_path / "p.json")]) == 2
    assert not (tmp_path / "p.json").exists()


def test_written_files_are_utf8_with_lf_and_a_final_newline(tmp_path):
    path = tmp_path / "deep" / "out.json"
    write(path, {"name": NAME, "lines": ["a", "b"]})
    raw = path.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"}\n")
    assert NAME.encode() in raw  # not \\u escapes


@pytest.mark.parametrize("name", sorted(COMMITTED))
def test_the_cli_writes_what_the_drift_check_expects(tmp_path, name):
    out = tmp_path / f"{name}.json"
    args = ["export-web", "--pack", str(PACK)] if name == "pack" else ["openapi"]
    assert main([*args, "--out", str(out)]) == 0
    assert out.read_bytes() == made_now(name).encode("utf-8")


def test_every_operation_declares_the_503_body():
    """Derived from the schema: a new endpoint is checked without editing the test."""
    spec = openapi_document()
    ref = "#/components/schemas/ServiceUnavailable"
    operations = [(path, op) for path, ops in spec["paths"].items() for op in ops.values()]
    assert operations
    for path, op in operations:
        schema = op["responses"]["503"]["content"]["application/json"]["schema"]
        assert schema == {"$ref": ref}, path
    enum = spec["components"]["schemas"]["ServiceUnavailable"]["properties"]["type"]["enum"]
    assert set(enum) == {
        "database_unavailable",
        "search_timeout",
        "semantic_unavailable",
        "agent_unavailable",
        "agent_busy",
    }


# --- archive.json schema (DESIGN 11.2) ---


def without_defaults(node):
    if isinstance(node, dict):
        return {k: without_defaults(v) for k, v in node.items() if k != "default"}
    if isinstance(node, list):
        return [without_defaults(v) for v in node]
    return node


def test_archive_models_the_api_declares_agree_with_its_own():
    """openapi_document() keeps FastAPI's schema for a shared model; the PWA reads
    archive.json with it, so the two must describe the same thing."""
    api = create_app(create_engine("postgresql+psycopg://")).openapi()["components"]["schemas"]
    shared = set(archive_schemas()) & set(api)
    assert {"DocumentOut", "SourceOut", "Snippet", "MediaRef"} <= shared
    for name in shared:
        assert without_defaults(archive_schemas()[name]) == without_defaults(api[name]), name


def test_the_openapi_document_carries_the_archive():
    schemas = openapi_document()["components"]["schemas"]
    assert set(archive_schemas()) <= set(schemas)
    assert schemas["Archive"]["properties"]["version"]["const"] == ARCHIVE_VERSION
    assert "year" in schemas["ArchiveRow"]["required"]


@pytest.mark.parametrize(
    ("at", "year"),
    [
        (datetime(2008, 12, 31, 15, 59, 59, tzinfo=UTC), 2008),  # 23:59:59 in Shanghai
        (datetime(2008, 12, 31, 16, 0, tzinfo=UTC), 2009),  # 00:00 on 1 January there
    ],
)
def test_shanghai_year(at, year):
    assert shanghai_year(at) == year
    assert SearchQuery(**{"from": year}).published_from() <= at  # the filter's own bound
    assert at < SearchQuery(**{"to": year}).published_before()


def test_export_static_needs_a_database_url(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert main(["export-static", "--out", str(tmp_path / "a.json")]) == 2
    assert not (tmp_path / "a.json").exists()


def test_the_web_fixture_is_an_archive_this_backend_writes():
    """web/src/api/fixtures/archive.json was made by the export
    (scripts/fixtures/make_static_archive.py); a field renamed since fails here."""
    raw = (ROOT / "web" / "src" / "api" / "fixtures" / "archive.json").read_bytes()
    archive = Archive.model_validate_json(raw)
    assert archive.model_dump(mode="json") == json.loads(raw)  # nothing extra, nothing dropped
    assert [r.id for r in archive.rows] == [d.id for d in archive.documents]
