"""The engine passes a connect timeout to the driver (DESIGN 4.3, "Connection"):
on Windows, `localhost` can hang forever on IPv6 without one."""

from __future__ import annotations

import pytest

from fanchive.db.engine import CONNECT_TIMEOUT_S, make_engine


class Refused(Exception):
    pass


def test_the_driver_is_asked_for_a_connect_timeout(monkeypatch):
    engine = make_engine("postgresql+psycopg://u:p@127.0.0.1:5432/x_test")
    seen: dict = {}

    def connect(*args, **kwargs):  # what the driver's connect() would receive
        seen.update(kwargs)
        raise Refused  # stop before any network

    monkeypatch.setattr(engine.dialect, "connect", connect)
    with pytest.raises(Refused):
        engine.connect()
    assert seen["host"] == "127.0.0.1"  # the patch saw the real arguments
    assert seen["connect_timeout"] == CONNECT_TIMEOUT_S
