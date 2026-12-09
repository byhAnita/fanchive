"""The console script must be installed and runnable, and `crawl` wired correctly.

The first test guards the packaging itself: a wrong `[project.scripts]` path or
a package that is not installed fails here, not on first use. The crawl tests
call main() in-process with a fake transport; none reaches the network.
"""

import shutil
import subprocess
from importlib.metadata import version
from pathlib import Path

import httpx
import pytest

from fanchive import cli
from fanchive.cli import main
from fanchive.fetch.http import Fetcher
from fanchive.fetch.limiter import RateLimiter

PACK = Path(__file__).resolve().parents[2] / "packs" / "lina.yaml"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "sina_blog"


def test_console_script_reports_installed_version() -> None:
    exe = shutil.which("fanchive")
    assert exe is not None, "console script `fanchive` is not on PATH; run via `uv run pytest`"

    result = subprocess.run([exe, "--version"], capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"fanchive {version('fanchive')}"


# --- fanchive crawl (DESIGN 5.5) ---


def crawl_args(tmp_path: Path, source: str = "lina_blog") -> list[str]:
    return ["crawl", "--pack", str(PACK), "--source", source, "--data-dir", str(tmp_path)]


def test_crawl_without_a_data_dir_stops(monkeypatch, capsys):
    monkeypatch.delenv("DATA_DIR", raising=False)
    with pytest.raises(SystemExit) as exc:
        main(["crawl", "--pack", str(PACK), "--source", "lina_blog"])
    assert exc.value.code == 2
    assert "--data-dir or set DATA_DIR" in capsys.readouterr().err


def test_crawl_of_a_type_without_adapter_exits_2_and_creates_nothing(
    tmp_path, pack_file_with_tieba_on, capsys
):
    data_dir = tmp_path / "data"
    args = ["crawl", "--pack", str(pack_file_with_tieba_on), "--source", "tieba_lina"]
    assert main([*args, "--data-dir", str(data_dir)]) == 2
    assert "no adapter for type 'tieba_bar'" in capsys.readouterr().err
    assert not data_dir.exists()


@pytest.mark.parametrize(
    "source, env_delay, message",
    [
        ("lina_blogg", None, "no source 'lina_blogg'"),
        ("lina_official", None, "disabled"),
        ("lina_blog", "1", "below the 3.0 s floor"),
    ],
)
def test_crawl_setup_errors_exit_2_and_create_nothing(
    tmp_path, monkeypatch, capsys, source, env_delay, message
):
    if env_delay is None:
        monkeypatch.delenv("CRAWL_MIN_DELAY_SECONDS", raising=False)
    else:
        monkeypatch.setenv("CRAWL_MIN_DELAY_SECONDS", env_delay)
    assert main(crawl_args(tmp_path, source)) == 2
    assert message in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def fake_fetcher(monkeypatch, clock, handler) -> None:
    """Make the command's Fetcher use a fake transport and the fake clock,
    keeping the delay the command configured."""
    real = Fetcher  # the class itself, also when cli.Fetcher is already patched

    def make(limiter):
        fake_limiter = RateLimiter(limiter.min_delay_s, clock=clock, sleep=clock.sleep)
        return real(fake_limiter, transport=httpx.MockTransport(handler), sleep=clock.sleep)

    monkeypatch.setattr(cli, "Fetcher", make)


def blog_site(request: httpx.Request) -> httpx.Response:
    name = str(request.url).rsplit("/", 1)[1]
    if name.startswith("articlelist_"):
        page = name.removesuffix(".html").rsplit("_", 1)[1]
        return httpx.Response(200, content=(FIXTURES / f"list_{page}.html").read_bytes())
    return httpx.Response(200, content=(FIXTURES / "post_4c6f81f60100hbps.html").read_bytes())


def test_crawl_runs_to_the_end_and_marks_the_run_finished(tmp_path, monkeypatch, clock):
    monkeypatch.delenv("CRAWL_MIN_DELAY_SECONDS", raising=False)
    fake_fetcher(monkeypatch, clock, blog_site)
    assert main(crawl_args(tmp_path)) == 0
    (run,) = (tmp_path / "raw" / "sina_blog" / "lina_blog").iterdir()
    assert (run / "finished.json").exists()
    assert len((run / "manifest.jsonl").read_text(encoding="utf-8").splitlines()) == 6
    assert clock.sleeps == [3.0] * 5  # six requests, the floor between each


def test_crawl_that_stops_exits_1_and_says_how_to_resume(tmp_path, monkeypatch, clock, capsys):
    def down(request):
        raise httpx.ConnectError("network down")

    fake_fetcher(monkeypatch, clock, down)
    assert main(crawl_args(tmp_path)) == 1
    err = capsys.readouterr().err
    assert "stopped" in err and "again to resume" in err


def test_a_refused_crawl_exits_1_and_says_to_start_a_new_run(tmp_path, monkeypatch, clock, capsys):
    mirror = FIXTURES.parent / "baidu_mirror"

    def refusing_mirror(request):
        home = "action=home" in str(request.url)
        name = "home.html" if home else "list_refused.txt"
        return httpx.Response(200, content=(mirror / name).read_bytes())

    fake_fetcher(monkeypatch, clock, refusing_mirror)
    assert main(crawl_args(tmp_path, "lina_weibo_baidu")) == 1
    err = capsys.readouterr().err
    assert "refused" in err and "--new-run" in err
    assert "again to resume" not in err


def test_new_run_flag_starts_a_second_run(tmp_path, monkeypatch, clock):
    def down(request):
        raise httpx.ConnectError("network down")

    fake_fetcher(monkeypatch, clock, down)
    assert main(crawl_args(tmp_path)) == 1
    runs = tmp_path / "raw" / "sina_blog" / "lina_blog"
    (stopped,) = runs.iterdir()
    stopped.rename(runs / "20000101T000000Z")  # older, so a new run gets another name
    fake_fetcher(monkeypatch, clock, blog_site)
    assert main([*crawl_args(tmp_path), "--new-run"]) == 0
    old, new = sorted(runs.iterdir())
    assert not (old / "finished.json").exists() and (new / "finished.json").exists()
