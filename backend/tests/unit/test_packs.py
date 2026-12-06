"""Pack loading (DESIGN 5.5): the real packs/lina.yaml, and broken copies of it."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from fanchive.packs import PackError, UnimplementedSourceConfig, load_pack
from fanchive.sources.sina_blog import SinaBlogConfig

PACK = Path(__file__).resolve().parents[3] / "packs" / "lina.yaml"
TEXT = PACK.read_text(encoding="utf-8")


def test_the_real_pack_loads():
    pack = load_pack(PACK)
    assert pack.pack == "lina"
    assert pack.range.from_ == date(2005, 1, 1)
    blog = pack.source("lina_blog")
    assert isinstance(blog, SinaBlogConfig)
    assert (blog.uid, blog.blog_host, blog.role) == ("1282376182", "nana223", "idol")
    tieba = pack.source("tieba_lina")
    assert isinstance(tieba, UnimplementedSourceConfig) and not tieba.enabled


def test_unknown_source_key_names_the_known_ones():
    with pytest.raises(KeyError, match="known: lina_weibo_baidu, lina_blog"):
        load_pack(PACK).source("lina_blogg")


def broken(tmp_path: Path, old: str, new: str) -> Path:
    assert TEXT.count(old) == 1, old
    path = tmp_path / "pack.yaml"
    path.write_text(TEXT.replace(old, new), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "old, new, message",
    [
        ("    blog_host: nana223", "    blog_hots: nana223", "blog_hots"),  # typo, known type
        ('    uid: "1282376182"', "    uid: 1282376182", "uid"),  # YAML reads an int
        ("    key: lina_official", "    key: lina_blog", "used twice"),
        ("    key: lina_blog", '    key: "lina:blog"', "pattern"),  # not a folder name
        ("  from: 2005-01-01", "  from: 2027-01-01", "after to"),
        ("featured_boost: 0.2", "featured_boost: 0.2\nfeature_boost: 0.2", "feature_boost"),
        ("    role: fan\n    only_featured", "    role: nobody\n    only_featured", "role"),
    ],
    ids=["typo", "unquoted id", "duplicate key", "colon in key", "range", "top level", "role"],
)
def test_broken_packs_are_refused_with_a_pointer(tmp_path, old, new, message):
    with pytest.raises(PackError, match=message):
        load_pack(broken(tmp_path, old, new))


def test_yaml_tags_that_build_python_objects_are_refused(tmp_path):
    # yaml.load / unsafe_load would call float("0.2") here and accept the pack.
    path = broken(
        tmp_path, "featured_boost: 0.2", 'featured_boost: !!python/object/apply:float ["0.2"]'
    )
    with pytest.raises(PackError, match="not valid YAML"):
        load_pack(path)
