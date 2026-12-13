"""Command-line entry point: `fanchive <command>`.

crawl (DESIGN 5.5), load (DESIGN 4.3), search (DESIGN 7.4), serve (DESIGN 8.3),
openapi and export-web (DESIGN 9.2 7a), export-static (DESIGN 11.2),
eval check (DESIGN 10.1, 3-1), models fetch, embed and eval search (DESIGN 10.1, 3-2),
eval claims (DESIGN 10.1, 3-5) are here.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import httpx
import uvicorn
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from fanchive.agent.llm import CONNECT_TIMEOUT_S
from fanchive.agent.providers import DEEPSEEK, PROVIDERS
from fanchive.agent.verify import MAX_OUTPUT_TOKENS, TOP_K
from fanchive.api.app import create_app
from fanchive.api.semantic import SemanticSetupError, load_semantic
from fanchive.api.settings import SettingsError, read_settings
from fanchive.crawl import SourceSetupError, crawl
from fanchive.db.engine import NoDatabaseUrl, database_url, make_engine
from fanchive.embed.encoder import ModelMissing, load_encoder
from fanchive.embed.fetch import ModelFetchError, fetch_model
from fanchive.embed.specs import SPECS
from fanchive.embed.store import embed_documents
from fanchive.evalclaims import (
    EVAL_LLM_TIMEOUT_S,
    EVAL_MODEL,
    KEY_ENV,
    THINKING_OUTPUT_TOKENS,
    EvalRun,
    Outcome,
    default_layout,
    default_out,
    git_commit,
    load_run,
    predicted,
    provider_for,
    run_claims,
    save,
)
from fanchive.evalclaims import Flags as ClaimFlags
from fanchive.evalclaims import report as claims_report
from fanchive.evalsearch import NoEmbeddings, document_keys, report, run_model
from fanchive.evalsets import EvalSetError, all_keys, load_claims, load_search, missing_keys
from fanchive.export import openapi_document, web_pack, write
from fanchive.fetch.http import Fetcher, FetchError, NotFound
from fanchive.fetch.limiter import MIN_DELAY_FLOOR_S, RateLimiter
from fanchive.fetch.store import RawStore, RunNotFound
from fanchive.load import LoadError, load
from fanchive.normalize.dates import SHANGHAI
from fanchive.packs import PackError, load_pack
from fanchive.search.query import SearchQuery
from fanchive.search.service import SearchError, SearchPage, search
from fanchive.search.snippet import Segment
from fanchive.sources.base import ParseError, Refused
from fanchive.static import ExportError, archive_bytes, build_archive, sha256_hex

EXIT_STOPPED = 1  # crawl: started and stopped, rerun to resume; load: the database refused
EXIT_USAGE = 2  # nothing was fetched or written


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

    p_load = commands.add_parser("load", help="write one finished crawl run into Postgres")
    p_load.add_argument("--pack", type=Path, required=True, help="path to packs/<idol>.yaml")
    p_load.add_argument("--source", required=True, help="the source's key in the pack")
    p_load.add_argument("--run", help="run id, e.g. 20261206T091348Z; default: newest finished")
    p_load.add_argument("--data-dir", type=Path, help="default: $DATA_DIR")

    p_search = commands.add_parser("search", help="search $DATABASE_URL; hits shown as [[...]]")
    for name, what in (("all", "every one"), ("any", "at least one"), ("not", "none")):
        p_search.add_argument(f"--{name}", action="append", default=[], help=f"{what} of these")
    p_search.add_argument("--regex", help="Postgres regex (~*), on folded text")
    p_search.add_argument("--from", type=int, dest="year_from", help="first year (Shanghai)")
    p_search.add_argument("--to", type=int, dest="year_to", help="last year (Shanghai)")
    for name in ("platform", "source", "role", "lang"):
        p_search.add_argument(f"--{name}", action="append", default=[])
    p_search.add_argument("--sort", default="newest", help="newest or oldest")
    p_search.add_argument("--page", type=int, default=1)
    p_search.add_argument("--page-size", type=int, default=20)

    p_serve = commands.add_parser("serve", help="run the API on $DATABASE_URL (uvicorn)")
    p_serve.add_argument("--host", default="127.0.0.1", help="default: 127.0.0.1 (this machine)")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument(
        "--forwarded-allow-ips",
        help="proxy addresses whose X-Forwarded-For names the client (comma-separated); "
        "default: uvicorn's own, 127.0.0.1 only (DESIGN 11.3)",
    )

    p_openapi = commands.add_parser("openapi", help="write the API's OpenAPI JSON; no database")
    p_openapi.add_argument("--out", type=Path, required=True, help="e.g. ../web/openapi.json")

    p_export = commands.add_parser("export-web", help="write the pack's theme and profile JSON")
    p_export.add_argument("--pack", type=Path, required=True, help="path to packs/<idol>.yaml")
    p_export.add_argument(
        "--out", type=Path, required=True, help="e.g. ../web/src/generated/pack.json"
    )

    p_static = commands.add_parser(
        "export-static", help="write archive.json for static mode from $DATABASE_URL"
    )
    p_static.add_argument("--out", type=Path, required=True, help="e.g. ../data/archive.json")
    p_static.add_argument(
        "--sha256-out",
        type=Path,
        help="also write the file's SHA-256, e.g. ../web/static-data.sha256",
    )

    p_eval = commands.add_parser("eval", help="the Phase 3 eval sets (DESIGN 10.1)")
    eval_commands = p_eval.add_subparsers(dest="eval_command", required=True)
    p_check = eval_commands.add_parser(
        "check", help="load both sets and check every document key against $DATABASE_URL"
    )
    p_check.add_argument("--dir", type=Path, required=True, help="e.g. ../eval")
    p_esearch = eval_commands.add_parser(
        "search", help="recall@10 and nDCG@10: keyword, vector and hybrid, per model"
    )
    p_esearch.add_argument("--dir", type=Path, required=True, help="e.g. ../eval")
    p_esearch.add_argument("--model", action="append", required=True, choices=sorted(SPECS))
    p_esearch.add_argument("--data-dir", type=Path, help="default: $DATA_DIR")

    p_eclaims = eval_commands.add_parser(
        "claims",
        help="fact-check every claim of one split through verify() (DESIGN 10.1, 3-5); "
        "spends credits unless --no-llm or --report",
    )
    p_eclaims.add_argument("--dir", type=Path, help="e.g. ../eval")
    p_eclaims.add_argument("--split", choices=["dev", "test"], help="no default, on purpose")
    p_eclaims.add_argument("--data-dir", type=Path, help="default: $DATA_DIR")
    p_eclaims.add_argument("--provider", default=DEEPSEEK.name, choices=sorted(PROVIDERS))
    p_eclaims.add_argument("--model", help="default: the provider's default model")
    p_eclaims.add_argument(
        "--context",
        choices=["all", "retrieved"],
        default="all",
        help="all: the whole archive, as shipped (falls back to retrieval past its size guard)",
    )
    p_eclaims.add_argument("--thinking", choices=["off", "on"], default="off")
    p_eclaims.add_argument(
        "--layout",
        choices=["claim-first", "docs-first"],
        help="default as shipped: docs-first with --context all, claim-first with retrieved",
    )
    p_eclaims.add_argument("--repeat", type=int, default=1)
    p_eclaims.add_argument(
        "--top", type=int, default=TOP_K, help=f"posts retrieved (default {TOP_K}, as shipped)"
    )
    p_eclaims.add_argument(
        "--max-output-tokens",
        type=int,
        help=f"default {MAX_OUTPUT_TOKENS}, or {THINKING_OUTPUT_TOKENS} with --thinking on",
    )
    p_eclaims.add_argument("--no-llm", action="store_true", help="retrieval recall only, free")
    p_eclaims.add_argument("--out", type=Path, help="default: <data-dir>/eval-runs/<stamp>-...")
    p_eclaims.add_argument("--report", type=Path, help="reprint a stored run; no call made")

    p_models = commands.add_parser("models", help="embedding model files (DESIGN 10.1)")
    models_commands = p_models.add_subparsers(dest="models_command", required=True)
    p_fetch = models_commands.add_parser(
        "fetch", help="download a model's pinned files into <data-dir>/models/"
    )
    p_fetch.add_argument("name", choices=sorted(SPECS))
    p_fetch.add_argument("--data-dir", type=Path, help="default: $DATA_DIR")

    p_embed = commands.add_parser("embed", help="embed changed documents in $DATABASE_URL")
    p_embed.add_argument("--model", required=True, choices=sorted(SPECS))
    p_embed.add_argument("--data-dir", type=Path, help="default: $DATA_DIR")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "crawl":
        return _crawl(parser, args)
    if args.command == "load":
        return _load(parser, args)
    if args.command == "search":
        return _search(args)
    if args.command == "serve":
        return _serve(args)
    if args.command == "openapi":
        write(args.out, openapi_document())
        return 0
    if args.command == "export-web":
        return _export_web(args)
    if args.command == "export-static":
        return _export_static(args)
    if args.command == "eval":
        if args.eval_command == "search":
            return _eval_search(parser, args)
        if args.eval_command == "claims":
            return _eval_claims(parser, args)
        return _eval_check(args)
    if args.command == "models":
        return _models_fetch(parser, args)
    if args.command == "embed":
        return _embed(parser, args)
    return 0


def _data_dir(parser: argparse.ArgumentParser, args: argparse.Namespace) -> Path:
    data_dir = args.data_dir or (Path(os.environ["DATA_DIR"]) if "DATA_DIR" in os.environ else None)
    if data_dir is None:
        parser.error(f"{args.command}: pass --data-dir or set DATA_DIR")
    return data_dir


def _crawl(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    data_dir = _data_dir(parser, args)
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
    except SourceSetupError as exc:
        print(f"fanchive crawl: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except Refused as exc:  # saved in the run, so a resume would replay it
        print(f"fanchive crawl stopped: {exc}", file=sys.stderr)
        print(
            "Resuming would replay this refusal. Start a new run: the same command with"
            " --new-run. If a new run is refused too, stop (docs/ETHICS.md).",
            file=sys.stderr,
        )
        return EXIT_STOPPED
    except (FetchError, NotFound, ParseError) as exc:
        print(f"fanchive crawl stopped: {exc}", file=sys.stderr)
        print("Run the same command again to resume.", file=sys.stderr)
        return EXIT_STOPPED
    finally:
        fetcher.close()
    return 0


def _load(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    data_dir = _data_dir(parser, args)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        engine = make_engine(database_url())
        pack = load_pack(args.pack)
        counts = load(engine, pack, args.source, RawStore(data_dir), run_id=args.run)
    except (
        NoDatabaseUrl,
        PackError,
        KeyError,  # no such source key in the pack
        OSError,
        SourceSetupError,
        RunNotFound,
        ParseError,
        LoadError,
    ) as exc:
        print(f"fanchive load: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except SQLAlchemyError as exc:
        print(f"fanchive load: the database refused, nothing was written: {exc}", file=sys.stderr)
        return EXIT_STOPPED
    print(
        f"inserted {counts.inserted}, updated {counts.updated}, "
        f"unchanged {counts.unchanged}, out of range {counts.out_of_range}"
    )
    return 0


def _search(args: argparse.Namespace) -> int:
    params = {
        key: value
        for key, value in vars(args).items()
        if key not in ("command", "year_from", "year_to") and value is not None
    }
    params |= {"from": args.year_from, "to": args.year_to}
    try:
        query = SearchQuery.model_validate(params)
        engine = make_engine(database_url())
        page = search(engine, query)
    except ValidationError as exc:
        print(f"fanchive search: {_messages(exc)}", file=sys.stderr)
        return EXIT_USAGE
    except (NoDatabaseUrl, SearchError) as exc:
        print(f"fanchive search: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except SQLAlchemyError as exc:
        print(f"fanchive search: the database refused: {exc}", file=sys.stderr)
        return EXIT_STOPPED
    # A console in a legacy code page cannot print every emoji: show those escaped, not crash.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    for line in _render(page):
        print(line)
    return 0


class _AppLogHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """Marks the handler serve attaches, so a second start replaces it."""


def _log_app_to_stderr() -> None:
    """uvicorn configures only its own loggers. Without a handler on `fanchive`, the
    INFO lines of our modules (one per agent call, DESIGN 10.1) are dropped."""
    logger = logging.getLogger("fanchive")
    for old in [h for h in logger.handlers if isinstance(h, _AppLogHandler)]:
        logger.removeHandler(old)  # replaced, never doubled, and bound to today's stderr
    handler = _AppLogHandler()  # sys.stderr, as uvicorn's own lines
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False  # a root handler (if any) would print every line twice


def _serve(args: argparse.Namespace) -> int:
    try:
        settings = read_settings()
        engine = make_engine(database_url())  # connects on the first request, not here
    except (NoDatabaseUrl, SettingsError) as exc:
        print(f"fanchive serve: {exc}", file=sys.stderr)
        return EXIT_USAGE
    try:
        semantic = load_semantic(engine, settings)  # connects to the database when on
    except (SemanticSetupError, SQLAlchemyError) as exc:
        print(f"fanchive serve: semantic sort: {exc}", file=sys.stderr)
        return EXIT_STOPPED
    if semantic is not None:
        c = semantic.counts
        print(
            f"fanchive serve: semantic sort on ({semantic.encoder.spec.name}): "
            f"{c.current} documents with a vector, {c.pending} without (run embed)",
            file=sys.stderr,
        )
    encoder = semantic.encoder if semantic is not None else None
    proxy = {}
    if args.forwarded_allow_ips:
        proxy = {"proxy_headers": True, "forwarded_allow_ips": args.forwarded_allow_ips}
    _log_app_to_stderr()
    uvicorn.run(create_app(engine, settings, encoder), host=args.host, port=args.port, **proxy)
    return 0


def _export_web(args: argparse.Namespace) -> int:
    try:
        data = web_pack(load_pack(args.pack))
    except PackError as exc:
        print(f"fanchive export-web: {exc}", file=sys.stderr)
        return EXIT_USAGE
    write(args.out, data)
    return 0


def _export_static(args: argparse.Namespace) -> int:
    try:
        engine = make_engine(database_url())
    except NoDatabaseUrl as exc:
        print(f"fanchive export-static: {exc}", file=sys.stderr)
        return EXIT_USAGE
    try:
        archive = build_archive(engine)
    except (ExportError, SQLAlchemyError, SearchError) as exc:
        print(f"fanchive export-static: {exc}", file=sys.stderr)
        return EXIT_STOPPED
    data = archive_bytes(archive)
    digest = sha256_hex(data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(data)
    if args.sha256_out is not None:
        args.sha256_out.write_bytes(f"{digest}\n".encode("ascii"))
    print(f"{len(archive.rows)} documents, {len(data)} bytes, sha256 {digest}")
    return 0


def _eval_check(args: argparse.Namespace) -> int:
    try:
        search_cases = load_search(args.dir)
        claim_cases = load_claims(args.dir)
        engine = make_engine(database_url())
    except (EvalSetError, NoDatabaseUrl, OSError) as exc:
        print(f"fanchive eval check: {exc}", file=sys.stderr)
        return EXIT_USAGE
    keys = all_keys(search_cases, claim_cases)
    try:
        missing = missing_keys(engine, keys)
    except SQLAlchemyError as exc:
        print(f"fanchive eval check: the database refused: {exc}", file=sys.stderr)
        return EXIT_STOPPED
    unchecked = sum(not case.checked for case in [*search_cases, *claim_cases])
    print(
        f"{len(search_cases)} queries, {len(claim_cases)} claims, {len(keys)} posts named, "
        f"{len(missing)} missing, {unchecked} lines not yet checked by Yuhan"
    )
    for key in missing:
        print(f"missing: {key}")
    return EXIT_STOPPED if missing else 0


def _eval_search(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    models_dir = _data_dir(parser, args) / "models"
    try:
        cases = load_search(args.dir)
        engine = make_engine(database_url())
        encoders = [load_encoder(SPECS[name], models_dir) for name in dict.fromkeys(args.model)]
    except (EvalSetError, NoDatabaseUrl, ModelMissing, OSError) as exc:
        print(f"fanchive eval search: {exc}", file=sys.stderr)
        return EXIT_USAGE
    try:
        keys = document_keys(engine)
        runs = [run_model(engine, cases, encoder, keys) for encoder in encoders]
    except NoEmbeddings as exc:
        print(f"fanchive eval search: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except SQLAlchemyError as exc:
        print(f"fanchive eval search: the database refused: {exc}", file=sys.stderr)
        return EXIT_STOPPED
    print("\n".join(report(runs, cases)))
    return 0


def _eval_claims(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    if args.report is not None:
        try:
            stored = load_run(args.report)
        except (OSError, ValidationError) as exc:
            print(f"fanchive eval claims: {exc}", file=sys.stderr)
            return EXIT_USAGE
        print("\n".join(claims_report(stored)))
        return 0
    if args.dir is None or args.split is None:
        parser.error("eval claims: pass --dir and --split (dev or test), or --report PATH")
    if args.top < 1:
        parser.error("eval claims: --top must be at least 1")
    if args.repeat < 1:
        parser.error("eval claims: --repeat must be at least 1")
    provider = PROVIDERS[args.provider]
    model = args.model or provider.default_model
    if model not in provider.models:
        parser.error(f"eval claims: {provider.name} has no model {model!r}")
    key = "" if args.no_llm else os.environ.get(KEY_ENV.get(provider.name, ""), "")
    if not args.no_llm and not key:
        print(
            f"fanchive eval claims: set {KEY_ENV.get(provider.name)} in the shell "
            "(or pass --no-llm); this run spends credits",
            file=sys.stderr,
        )
        return EXIT_USAGE
    try:
        cases = [c for c in load_claims(args.dir) if c.split == args.split]
    except (EvalSetError, OSError) as exc:
        print(f"fanchive eval claims: {exc}", file=sys.stderr)
        return EXIT_USAGE
    unchecked = [c.id for c in cases if not c.checked]
    if unchecked:
        print(
            f"fanchive eval claims: not yet checked by Yuhan: {', '.join(unchecked)}",
            file=sys.stderr,
        )
        return EXIT_USAGE
    data_dir = _data_dir(parser, args)
    provider = provider_for(provider, args.thinking)
    flags = ClaimFlags(
        split=args.split,
        provider=provider.name,
        model=model,
        context=args.context,
        thinking=args.thinking,
        layout=args.layout or default_layout(args.context),
        repeat=args.repeat,
        top=args.top,
        no_llm=args.no_llm,
        max_output_tokens=args.max_output_tokens
        or (THINKING_OUTPUT_TOKENS if args.thinking == "on" else MAX_OUTPUT_TOKENS),
    )
    try:
        settings = read_settings(os.environ)
        engine = make_engine(database_url())
        encoder = load_encoder(SPECS[EVAL_MODEL], data_dir / "models")
    except (SettingsError, NoDatabaseUrl, ModelMissing) as exc:
        print(f"fanchive eval claims: {exc}", file=sys.stderr)
        return EXIT_USAGE
    run = EvalRun(
        started_at=datetime.now(UTC),
        commit=git_commit(),
        flags=flags,
        claims=len(cases),
        runs=[],
    )
    out = args.out or default_out(data_dir, run)

    def progress(current: EvalRun, o: Outcome) -> None:
        save(current, out)
        if flags.no_llm:
            hit = bool(set(o.case.gold) & set(o.retrieved_keys))
            note = "gold retrieved" if hit else ("no gold" if not o.case.gold else "GOLD MISSED")
            print(f"{o.case.id} {note}", flush=True)
            return
        got = predicted(o)
        mark = "ok" if got == o.case.label else "XX"
        print(f"{o.case.id} {o.case.label[:5]:5} -> {got[:5]:5} {mark}", flush=True)

    timeout = httpx.Timeout(EVAL_LLM_TIMEOUT_S, connect=CONNECT_TIMEOUT_S)
    with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client:
        try:
            run_claims(
                engine, encoder, client, provider, key, cases, run,
                timeout_ms=settings.search_timeout_ms, on_outcome=progress,
            )  # fmt: skip
        except SQLAlchemyError as exc:
            run.stopped = f"the database refused: {exc}"
            save(run, out)
    print("\n".join(claims_report(run)))
    print(f"stored: {out}")
    return EXIT_STOPPED if run.stopped else 0


def _models_fetch(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    spec = SPECS[args.name]
    models_dir = _data_dir(parser, args) / "models"
    try:
        with httpx.Client(follow_redirects=True, timeout=60.0) as client:
            fetched = fetch_model(spec, models_dir, client)
    except ModelFetchError as exc:
        print(f"fanchive models fetch: {exc}", file=sys.stderr)
        return EXIT_STOPPED
    print(f"{spec.name}: {len(fetched)} files fetched, all {len(spec.files)} match their pins")
    return 0


def _embed(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    spec = SPECS[args.model]
    try:
        encoder = load_encoder(spec, _data_dir(parser, args) / "models")
        engine = make_engine(database_url())
    except (ModelMissing, NoDatabaseUrl) as exc:
        print(f"fanchive embed: {exc}", file=sys.stderr)
        return EXIT_USAGE
    try:
        c = embed_documents(engine, encoder)
    except SQLAlchemyError as exc:
        print(f"fanchive embed: the database refused: {exc}", file=sys.stderr)
        return EXIT_STOPPED
    print(
        f"{spec.name}: {c.inserted} inserted, {c.updated} updated, {c.unchanged} unchanged, "
        f"{c.deleted} deleted, {c.no_text} without text, {c.truncated} cut at "
        f"{spec.max_tokens} tokens, {c.seconds:.1f} s"
    )
    return 0


def _messages(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in err['loc']) or 'query'}: {err['msg']}" for err in exc.errors()
    )


def _marked(segments: list[Segment]) -> str:
    text = "".join(f"[[{s.text}]]" if s.hit else s.text for s in segments)
    return " ".join(text.splitlines())  # one line per result in a terminal


def _render(page: SearchPage) -> list[str]:
    pages = max(1, -(-page.total // page.page_size))
    lines = [f"{page.total} results, page {page.page} of {pages}"]
    for r in page.results:
        day = r.published_at.astimezone(SHANGHAI).date().isoformat()
        title = f" <{_marked(r.title)}>" if r.title is not None else ""
        snip = r.snippet
        body = ("... " if snip.cut_before else "") + _marked(snip.segments)
        body += " ..." if snip.cut_after else ""
        lines += [f"{day} {r.platform}{title}", f"    {body}", f"    {r.url}"]
    return lines
