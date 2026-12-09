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


# --- theme and profile (DESIGN 9.1 table, 9.2 7a) ---

FC_POST = "https://weibo.com/8247893918/5373651860063814"


def test_the_real_pack_has_the_fan_club_colour_and_the_profile_table():
    pack = load_pack(PACK)
    assert (pack.theme.color, pack.theme.color_source) == ("#FF8D25", "fc")
    sources = {s.id: s for s in pack.profile.sources}
    assert sources["fc"].url == FC_POST
    by_place: dict[str, list[str]] = {}
    for fact in pack.profile.facts:
        by_place.setdefault(fact.shown_on, []).append(fact.key)
    assert by_place["title"] == ["name", "english_name"]
    assert len(by_place["cover"]) == 5  # five short facts under the heading
    # The cover shows only the fan club's facts; Baike-only facts go to About.
    for fact in pack.profile.facts:
        if fact.shown_on in ("title", "cover"):
            assert fact.source == "fc", fact.key
    refs = {f.key: f.ref for f in pack.profile.facts if f.ref}
    assert set(refs) == {"blood_type", "height"}
    # Every cover fact has its emoji; nothing else has one (DESIGN 9.3).
    emoji = {f.key: f.emoji for f in pack.profile.facts if f.emoji}
    assert emoji == {
        "nickname": "\u2744\ufe0f",
        "birthday": "\U0001f382",
        "star_sign": "\u2653",
        "hobby": "\U0001f3a4",
        "fan_name": "\U0001f350",
    }


def test_a_pack_without_theme_and_profile_still_loads(tmp_path):
    start = TEXT.index("theme:\n")
    end = TEXT.index("# The project is about")
    path = tmp_path / "pack.yaml"
    path.write_text(TEXT[:start] + TEXT[end:], encoding="utf-8")
    pack = load_pack(path)
    assert (pack.theme, pack.profile) == (None, None)


CAKE = "emoji: \U0001f382 }"  # the birthday fact's emoji, the only one in the pack


@pytest.mark.parametrize(
    "old, new, message",
    [
        ('"1983-02-23" }, source: fc', '"1983-02-23" }, source: xx', "no profile source"),
        ("  color_source: fc", "  color_source: bk2", "color_source"),
        ("{ key: hobby,", "{ key: nickname,", "fact key 'nickname' used twice"),
        ("    - id: bk\n", "    - id: fc\n", "profile source id 'fc' used twice"),
        ("      url: https://weibo.com/", "      url: http://weibo.com/", "pattern"),
        ('  color: "#FF8D25"', '  color: "#FF8D2"', "pattern"),
        ("fc, shown_on: title }\n    - { key: nick", "fc, shown_on: home }\n    - { key: nick",
         "shown_on"),
        ("  icon: snowflake", "  icon: snowflake\n  font: serif", "font"),
        ("en: Hobby }", "}", "en"),
        (CAKE, "emoji: cake }", "emoji"),
        (CAKE, 'emoji: "\U0001f382 x" }', "emoji"),
        (CAKE, 'emoji: "" }', "emoji"),
        (CAKE, "emoji: " + "\U0001f382" * 9 + " }", "emoji"),
    ],
    ids=[
        "fact source", "colour source", "fact key twice", "source id twice", "http",
        "colour", "shown_on", "unknown theme key", "label without en", "ascii emoji",
        "emoji with ascii", "empty emoji", "emoji too long",
    ],
)  # fmt: skip
def test_broken_profiles_are_refused(tmp_path, old, new, message):
    with pytest.raises(PackError, match=message):
        load_pack(broken(tmp_path, old, new))
