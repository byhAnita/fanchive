from __future__ import annotations

import pkgutil
import subprocess
import sys

import pytest

import fanchive.sources
from fanchive.sources.base import registered_types, source_class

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
