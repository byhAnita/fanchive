from __future__ import annotations

import pkgutil
import subprocess
import sys
from pathlib import Path

import pytest

import fanchive.sources
from fanchive.packs import load_pack
from fanchive.sources.base import registered_types, source_class

PACK = Path(__file__).resolve().parents[3] / "packs" / "lina.yaml"
CONTRACT_MODULES = {"base"}  # the only module in sources/ that is not an adapter


def test_fresh_interpreter_finds_adapter_by_pack_type():
    # A new process has imported no adapter module; source_class() must find it alone.
    code = (
        "from fanchive.sources.base import source_class; print(source_class('sina_blog').__name__)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout
    assert out.strip() == "SinaBlogSource"


def test_every_adapter_module_registers_a_type():
    # Derived from the folder, so a new adapter file is covered without editing this test.
    modules = {m.name for m in pkgutil.iter_modules(fanchive.sources.__path__)}
    registering = {path.rsplit(".", 1)[1] for path in registered_types().values()}
    assert modules - CONTRACT_MODULES == registering


def test_unknown_type_names_the_known_ones():
    with pytest.raises(KeyError, match="sina_blog"):
        source_class("no_such_type")


def test_an_adapter_takes_only_its_own_config():
    # The registry finds an adapter by a string, so the type checker cannot see that the
    # config passed in was validated by that adapter's model; own_config() checks it.
    configs = {cfg.type: cfg for cfg in load_pack(PACK).sources if cfg.type in registered_types()}
    assert set(configs) == set(registered_types())  # every adapter has a pack entry to try
    for adapter_type in configs:
        cls = source_class(adapter_type)
        for cfg_type, cfg in configs.items():
            if cfg_type == adapter_type:
                assert cls(cfg).source_key  # its own config is accepted
            else:
                with pytest.raises(TypeError, match=type(cfg).__name__):
                    cls(cfg)
