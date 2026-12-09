"""Raw store and CrawlContext: save before parse, manifest as checkpoint (DESIGN 5.5)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from fanchive.fetch.context import CrawlContext
from fanchive.fetch.http import NotFound, Response
from fanchive.fetch.store import RawRun, RawStore, RunNotFound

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


# --- Finding a run to load (DESIGN 4.3) ---


def finished_run_at(store, started):
    run = store.open_run("sina_blog", "lina_blog", now=started, new=True)
    run.finish({"items": 0}, started + timedelta(minutes=1))
    return run


def test_newest_finished_run_is_chosen_over_a_newer_unfinished_one(store):
    finished_run_at(store, T0)
    newest_finished = finished_run_at(store, T0 + timedelta(days=1))
    store.open_run("sina_blog", "lina_blog", now=T0 + timedelta(days=2), new=True)
    assert store.finished_run("sina_blog", "lina_blog").path == newest_finished.path


def test_named_run_is_used_even_if_older(store):
    older = finished_run_at(store, T0)
    finished_run_at(store, T0 + timedelta(days=1))
    assert store.finished_run("sina_blog", "lina_blog", older.id).path == older.path


@pytest.mark.parametrize(
    "run_id, message",
    [
        ("20261206T100000Z", "unfinished"),  # the run made below
        ("20261207T100000Z", "no run"),
        ("../../x", "not a run id"),
        ("20261206T100000Z/..", "not a run id"),
    ],
)
def test_a_named_run_that_cannot_be_loaded_is_refused(store, run_id, message):
    store.open_run("sina_blog", "lina_blog", now=T0)
    with pytest.raises(RunNotFound, match=message):
        store.finished_run("sina_blog", "lina_blog", run_id)


def test_no_finished_run_is_refused(store):
    with pytest.raises(RunNotFound, match="no finished run"):
        store.finished_run("sina_blog", "lina_blog")  # no folder at all
    store.open_run("sina_blog", "lina_blog", now=T0)
    with pytest.raises(RunNotFound, match="no finished run"):
        store.finished_run("sina_blog", "lina_blog")  # only an unfinished one


def test_responses_are_the_saved_200s_in_fetch_order(run):
    run.save(response(URL + "?b", b"b"), kind="post", name="b.html", fetched_at=T0)
    run.save_not_found(NotFound(URL + "?gone", 404), kind="post", fetched_at=T0)
    no_content = Response(URL + "?empty", URL + "?empty", 204, b"", None)
    run.save(no_content, kind="post", name="empty.html", fetched_at=T0)
    run.save(response(URL + "?a", b"a"), kind="post", name="a.html", fetched_at=T0)
    reopened = RawRun(run.raw_root, run.path)
    assert [item.body for item in reopened.responses()] == [b"b", b"a"]


def test_run_start_and_finish_records_read_back(run):
    run.finish({"items": 3}, T0 + timedelta(minutes=2))
    assert run.started_at == T0
    assert run.finished_record() == {
        "finished_at": (T0 + timedelta(minutes=2)).isoformat(),
        "counts": {"items": 3},
    }
