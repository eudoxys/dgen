"""Shared test setup

Set `DGEN_CACHEDIR` to keep downloaded data in a folder other than the
`cache` package default (inside site-packages, so lost on every fresh
install, e.g., in CI).

The `offline` fixture replaces the weather, EIA, and population inputs of
`dgen.dg` with synthetic ones, points the cache at a temporary folder, and
turns off the cache archives, so tests that use it need no network.
"""

import os
import functools

import pytest

import cache.cache
from cache import Cache

if os.environ.get("DGEN_CACHEDIR"):
    Cache.CACHEDIR = os.environ["DGEN_CACHEDIR"]

@pytest.fixture
def offline(monkeypatch,tmp_path):
    """Synthetic inputs for `dgen.dg.DG` (population share 0.1)"""
    # pylint: disable=import-outside-toplevel
    import dgen.dg
    import synthetic
    monkeypatch.setattr(cache.cache,"ARCHIVES",[])
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    monkeypatch.setattr(dgen.dg.DG,"CACHEDIR",str(tmp_path))
    monkeypatch.setattr(dgen.dg,"Weather",synthetic.weather)
    monkeypatch.setattr(dgen.dg,"SmallScaleSolar",synthetic.smallscale)
    monkeypatch.setattr(dgen.dg.Population,"share",classmethod(lambda cls,s,c,y: 0.1))
    return functools.partial(monkeypatch.setattr,dgen.dg)
