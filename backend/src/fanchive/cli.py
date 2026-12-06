"""Command-line entry point: `fanchive <command>`.

Phase 0 has no commands yet. crawl, parse, load, snapshot and serve arrive in
Phase 1 (docs/ROADMAP.md).
"""

import argparse
from collections.abc import Sequence
from importlib.metadata import version


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fanchive")
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('fanchive')}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    build_parser().parse_args(argv)
    return 0
