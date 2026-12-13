"""The server's compose file gives the API its models (DESIGN 10.1, step 4)."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import yaml

ROOT = Path(__file__).resolve().parents[3]


def api_service() -> dict:
    compose = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))
    return compose["services"]["api"]


def mounts(service: dict) -> dict[PurePosixPath, str]:
    """Container path -> mode, from short-form `host:container[:mode]` volumes."""
    out = {}
    for item in service.get("volumes", []):
        parts = item.split(":")
        out[PurePosixPath(parts[1])] = parts[2] if len(parts) > 2 else "rw"
    return out


def test_the_api_reads_models_from_a_read_only_mount():
    service = api_service()
    models = PurePosixPath(service["environment"]["MODELS_DIR"])
    assert mounts(service).get(models) == "ro"


def test_embed_finds_the_same_models_with_no_flags():
    # `fanchive embed` reads $DATA_DIR/models; the one-off container must see the
    # folder the API loads from, or it embeds with one copy and serves another.
    env = api_service()["environment"]
    assert PurePosixPath(env["DATA_DIR"]) / "models" == PurePosixPath(env["MODELS_DIR"])


def test_the_model_is_off_unless_the_server_env_turns_it_on():
    env = api_service()["environment"]
    assert env["SEMANTIC_MODEL"] == "${SEMANTIC_MODEL:-}"


def test_the_fact_check_is_off_unless_the_server_env_turns_it_on():
    """Empty default (off); no provider key in the compose file (visitors send theirs)."""
    env = api_service()["environment"]
    assert env["AGENT_ENABLED"] == "${AGENT_ENABLED:-}"
    # Empty default = the whole archive (3-6); the server env can roll back to retrieved.
    assert env["AGENT_CONTEXT"] == "${AGENT_CONTEXT:-}"
    assert not [name for name in env if "KEY" in name.upper() or "DEEPSEEK" in name.upper()]


def test_the_api_has_a_memory_cap():
    assert api_service().get("mem_limit")
