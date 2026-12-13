"""The API without a database: settings, the OpenAPI guard, 503 when Postgres is
unreachable, and `fanchive serve` (DESIGN 8.3, 8.4)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine

from fanchive import cli
from fanchive.api.app import create_app
from fanchive.api.schemas import NEVER_SENT
from fanchive.api.settings import ApiSettings, SettingsError, read_settings
from fanchive.db.engine import make_engine
from fanchive.db.tables import DocumentRow
from fanchive.export import openapi_document

# For settings and schema tests: make_engine() does not connect until a request needs it.
CLOSED = "postgresql+psycopg://u:p@127.0.0.1:1/nothing_test"


def refusing_engine() -> Engine:
    """Every connection attempt fails the way psycopg fails on a server that is down.
    A real closed port takes the whole 10 s connect timeout on Windows (it retries)."""

    def connect() -> psycopg.Connection:
        raise psycopg.OperationalError("connection refused (test)")

    return create_engine("postgresql+psycopg://", creator=connect)


# --- settings ---


def test_settings_defaults():
    assert read_settings({}) == ApiSettings(cors_origins=(), search_timeout_ms=2000)


def test_cors_origins_are_a_comma_separated_list():
    env = {"API_CORS_ORIGINS": " http://localhost:5173 , https://fanchive.pages.dev,"}
    assert read_settings(env).cors_origins == (
        "http://localhost:5173",
        "https://fanchive.pages.dev",
    )


@pytest.mark.parametrize(
    "value",
    [
        "*",
        "http://localhost:5173,*",
        "https://fanchive.pages.dev/",  # a browser's Origin has no trailing slash
        "https://example.org/app",
        "localhost:5173",
        "ftp://example.org",
    ],
)
def test_cors_origins_refused(value):
    with pytest.raises(SettingsError, match="API_CORS_ORIGINS"):
        read_settings({"API_CORS_ORIGINS": value})


def test_a_wildcard_origin_is_refused_by_name():
    with pytest.raises(SettingsError, match="is refused; list the PWA origins"):
        read_settings({"API_CORS_ORIGINS": "*"})


def test_search_timeout():
    assert read_settings({"SEARCH_TIMEOUT_MS": "500"}).search_timeout_ms == 500
    assert read_settings({"SEARCH_TIMEOUT_MS": " "}).search_timeout_ms == 2000


@pytest.mark.parametrize("value", ["0", "-5", "2s", "1.5"])
def test_search_timeout_refused(value):
    with pytest.raises(SettingsError, match="SEARCH_TIMEOUT_MS"):
        read_settings({"SEARCH_TIMEOUT_MS": value})


def test_semantic_model_is_off_unless_set():
    settings = read_settings({"MODELS_DIR": "/models"})
    assert (settings.semantic_model, settings.models_dir) == (None, Path("/models"))


def test_semantic_model_and_its_folder():
    settings = read_settings({"SEMANTIC_MODEL": " e5-small ", "MODELS_DIR": "/models"})
    assert (settings.semantic_model, settings.models_dir) == ("e5-small", Path("/models"))


def test_semantic_model_must_be_a_spec():
    with pytest.raises(SettingsError, match="'e5' is not a model spec"):
        read_settings({"SEMANTIC_MODEL": "e5", "MODELS_DIR": "/models"})


def test_semantic_model_needs_models_dir():
    with pytest.raises(SettingsError, match="MODELS_DIR is not"):
        read_settings({"SEMANTIC_MODEL": "e5-small", "MODELS_DIR": " "})


# --- OpenAPI guard (DESIGN 8.2): derived from the schema, not a list of endpoints ---


def response_fields(schema: dict[str, Any]) -> set[str]:
    """Every property name reachable from any response of any path, and from
    archive.json (static mode, DESIGN 11.2), which no path serves."""
    components = schema["components"]["schemas"]
    seen: set[str] = set()
    names: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if ref is not None:
                name = ref.rsplit("/", 1)[1]
                if name not in seen:
                    seen.add(name)
                    walk(components[name])
            names.update(node.get("properties", {}))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for path in schema["paths"].values():
        for operation in path.values():
            walk(operation["responses"])
    walk({"$ref": "#/components/schemas/Archive"})
    return names


def test_no_response_carries_a_never_sent_field():
    fields = response_fields(openapi_document())
    assert {"snippet", "text_withheld", "years", "status", "rows"} <= fields  # walk reaches them
    assert fields & NEVER_SENT == set()


def test_never_sent_names_real_columns():
    """A renamed column would leave the guard checking a name nothing has."""
    assert NEVER_SENT <= set(DocumentRow.__table__.columns.keys())


def test_docs_are_under_api():
    client = TestClient(create_app(make_engine(CLOSED)))
    assert client.get("/api/openapi.json").status_code == 200
    assert client.get("/api/docs").status_code == 200


# --- database unreachable ---


@pytest.mark.parametrize("path", ["/api/health", "/api/search?all=x", "/api/sources"])
def test_unreachable_database_is_503(path):
    client = TestClient(create_app(refusing_engine()))
    response = client.get(path)
    assert response.status_code == 503
    assert response.json() == {
        "detail": "the database does not answer",
        "type": "database_unavailable",
    }
    assert response.headers["cache-control"] == "no-store"


# --- fanchive serve ---


@pytest.fixture
def ran(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kw: calls.append((app, kw)))
    return calls


def test_serve_runs_uvicorn_on_localhost_by_default(monkeypatch, ran):
    monkeypatch.setenv("DATABASE_URL", CLOSED)
    monkeypatch.setenv("API_CORS_ORIGINS", "http://localhost:5173")
    monkeypatch.setenv("SEARCH_TIMEOUT_MS", "700")
    assert cli.main(["serve"]) == 0
    ((app, kw),) = ran
    assert kw == {"host": "127.0.0.1", "port": 8000}
    assert app.state.settings == ApiSettings(("http://localhost:5173",), 700)
    assert cli.main(["serve", "--host", "0.0.0.0", "--port", "9000"]) == 0
    assert ran[1][1] == {"host": "0.0.0.0", "port": 9000}


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"API_CORS_ORIGINS": "*"}, "API_CORS_ORIGINS"),
        ({"DATABASE_URL": None}, "DATABASE_URL"),
    ],
)
def test_serve_refuses_bad_settings(monkeypatch, capsys, ran, env, message):
    monkeypatch.setenv("DATABASE_URL", CLOSED)
    for key, value in env.items():
        if value is None:
            monkeypatch.delenv(key)
        else:
            monkeypatch.setenv(key, value)
    assert cli.main(["serve"]) == cli.EXIT_USAGE
    assert message in capsys.readouterr().err
    assert ran == []


@pytest.fixture
def app_logger():
    """Whatever serve attaches to the `fanchive` logger is taken off again."""
    logger = logging.getLogger("fanchive")
    handlers, level, propagate = list(logger.handlers), logger.level, logger.propagate
    yield logger
    logger.handlers[:] = handlers
    logger.setLevel(level)
    logger.propagate = propagate


def test_serve_prints_the_apps_info_lines(monkeypatch, capfd, app_logger):
    """The per-call `agent verify` line is INFO from a fanchive.* logger. uvicorn sets up
    only its own loggers, so serve must give ours a handler, or the line goes nowhere
    (found in the 3-4 live run: no agent call had ever been logged by `serve`)."""

    def run(app, **kw):  # stands in for a request being served
        logging.getLogger("fanchive.agent.verify").info("agent verify: probe-line")

    monkeypatch.setattr(cli.uvicorn, "run", run)
    monkeypatch.setenv("DATABASE_URL", CLOSED)
    logging.getLogger().addHandler(stray := logging.StreamHandler())  # e.g. a basicConfig
    try:
        assert cli.main(["serve"]) == 0
        assert cli.main(["serve"]) == 0  # a second start in one process adds no second handler
    finally:
        logging.getLogger().removeHandler(stray)
    err = capfd.readouterr().err
    assert err.count("agent verify: probe-line") == 2
