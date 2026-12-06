"""Command-line entry point: `fanchive <command>`.

crawl is here (DESIGN 5.5); parse, load, snapshot and serve follow in Phase 1
(docs/ROADMAP.md).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

from fanchive.crawl import CrawlSetupError, crawl
from fanchive.fetch.http import Fetcher, FetchError, NotFound
from fanchive.fetch.limiter import MIN_DELAY_FLOOR_S, RateLimiter
from fanchive.fetch.store import RawStore
from fanchive.packs import load_pack
from fanchive.sources.base import ParseError

EXIT_STOPPED = 1  # the crawl started and stopped; rerun to resume
EXIT_USAGE = 2  # nothing was fetched


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fanchive")
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('fanchive')}")
    commands = parser.add_subparsers(dest="command")

    p_crawl = commands.add_parser("crawl", help="fetch one pack source into data/raw/")
    p_crawl.add_argument("--pack", type=Path, required=True, help="path to packs/<idol>.yaml")
    p_crawl.add_argument("--source", required=True, help="the source's key in the pack")
    p_crawl.add_argument("--data-dir", type=Path, help="default: $DATA_DIR")
    p_crawl.add_argument(
        "--new-run", action="store_true", help="start a new run instead of resuming"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "crawl":
        return _crawl(parser, args)
    return 0


def _crawl(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    data_dir = args.data_dir or (Path(os.environ["DATA_DIR"]) if "DATA_DIR" in os.environ else None)
    if data_dir is None:
        parser.error("crawl: pass --data-dir or set DATA_DIR")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # our own line per request is enough
    try:
        delay = float(os.environ.get("CRAWL_MIN_DELAY_SECONDS", MIN_DELAY_FLOOR_S))
        limiter = RateLimiter(delay)
        pack = load_pack(args.pack)
        pack.source(args.source)  # fail before opening a client or a run folder
    except (ValueError, KeyError, OSError) as exc:  # PackError is a ValueError
        print(f"fanchive crawl: {exc}", file=sys.stderr)
        return EXIT_USAGE

    fetcher = Fetcher(limiter)
    try:
        crawl(pack, args.source, RawStore(data_dir), fetcher, new_run=args.new_run)
    except CrawlSetupError as exc:
        print(f"fanchive crawl: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except (FetchError, NotFound, ParseError) as exc:
        print(f"fanchive crawl stopped: {exc}", file=sys.stderr)
        print("Run the same command again to resume.", file=sys.stderr)
        return EXIT_STOPPED
    finally:
        fetcher.close()
    return 0
