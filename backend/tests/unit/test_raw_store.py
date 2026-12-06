"""Raw store and CrawlContext: save before parse, manifest as checkpoint (DESIGN 5.5)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from fanchive.fetch.context import CrawlContext
from fanchive.fetch.http import NotFound, Response
from fanchive.fetch.store import RawRun, RawStore

T0 = datetime(2026, 12, 6, 10, 0, 0, tzinfo=UTC)
URL = "https://blog.example/s/blog_1.html"


def response(url: str = URL, body: bytes = b"<html>1</html>") -> Response:
    return Response(
        url=url, final_url=url, status=200, body=body, content_type="text/html; charset=UTF-8"
    )


@pytest.fixture
def store(tmp_path):
    return RawStore(tmp_path / "data")


@pytest.fixture
def run(store):
    return store.open_run("sina_blog", "lina_blog", now=T0)


def test_saved_response_reads_back_identically_after_reopening(store, run):
    saved = run.save(response(), kind="post", name="post_1.html", fetched_at=T0)
    reopened = RawRun(store.root, run.path)
    assert reopened.lookup(URL) == saved
    assert saved.raw_path == "sina_blog/lina_blog/20261206T100000Z/post_1.html"
    assert (store.root / saved.raw_path).read_bytes() == b"<html>1</html>"
    assert saved.content_type == "text/html; charset=UTF-8"


def test_manifest_line_follows_the_body_and_no_partial_file_remains(run):
    run.save(response(), kind="post", name="post_1.html", fetched_at=T0)
    line = json.loads((run.path / "manifest.jsonl").read_text(encoding="utf-8"))
    assert line["file"] == "post_1.html" and line["status"] == 200
    assert len(line["sha256"]) == 64
    assert sorted(p.name for p in run.path.iterdir()) == ["manifest.jsonl", "post_1.html"]


def test_a_recorded_404_raises_again_after_reopening(store, run):
    run.save_not_found(NotFound(URL, 404), kind="post", fetched_at=T0)
    with pytest.raises(NotFound):
        RawRun(store.root, run.path).lookup(URL)


def test_unknown_url_is_not_in_the_run(run):
    assert run.lookup(URL) is None


@pytest.mark.parametrize(
    "name", ["../post.html", "a/b.html", "manifest.jsonl", "finished.json", "x.part", "", ".hidden"]
)
def test_unsafe_or_reserved_names_are_refused(run, name):
    with pytest.raises(ValueError, match="allowed raw file name"):
        run.save(response(), kind="post", name=name, fetched_at=T0)


def test_one_url_and_one_name_per_run(run):
    run.save(response(), kind="post", name="post_1.html", fetched_at=T0)
    with pytest.raises(ValueError, match="already in run"):
        run.save(response(), kind="post", name="post_2.html", fetched_at=T0)
    with pytest.raises(ValueError, match="already used"):
        run.save(response(URL + "?x"), kind="post", name="post_1.html", fetched_at=T0)


def test_open_run_resumes_the_newest_unfinished_run(store, run):
    later = T0 + timedelta(hours=1)
    assert store.open_run("sina_blog", "lina_blog", now=later).path == run.path
    run.finish({"fetched": 0}, later)
    second = store.open_run("sina_blog", "lina_blog", now=later)
    assert second.path != run.path
    # Two runs on disk, the newer one unfinished: that one is resumed.
    assert store.open_run("sina_blog", "lina_blog", now=later + timedelta(hours=1)).path == (
        second.path
    )


def test_new_run_is_forced_on_request(store, run):
    later = T0 + timedelta(seconds=1)
    assert store.open_run("sina_blog", "lina_blog", now=later, new=True).path != run.path


@pytest.mark.parametrize("key", ["sina_blog:1282376182", "../x", "Lina"])
def test_folder_names_must_be_safe(store, key):
    with pytest.raises(ValueError, match="safe folder name"):
        store.open_run("sina_blog", key, now=T0)


# --- CrawlContext ---


def test_context_fetches_each_url_once_across_a_resume(store, run, make_fetcher):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        if request.url.path.endswith("gone.html"):
            return httpx.Response(404)
        return httpx.Response(200, content=b"page")

    gone = "https://blog.example/s/gone.html"
    first = CrawlContext(run, make_fetcher(handler), now=lambda: T0)
    item = first.get(URL, kind="post", name="post_1.html")
    with pytest.raises(NotFound):
        first.get(gone, kind="post", name="gone.html")
    assert first.counts == {"fetched": 1, "replayed": 0, "not_found": 1}

    # A new process: the same run folder, a fresh context and fetcher.
    resumed = CrawlContext(RawRun(store.root, run.path), make_fetcher(handler), now=lambda: T0)
    assert resumed.get(URL, kind="post", name="post_1.html") == item
    with pytest.raises(NotFound):
        resumed.get(gone, kind="post", name="gone.html")
    assert resumed.counts == {"fetched": 0, "replayed": 1, "not_found": 1}
    assert seen == [URL, gone]
