# SPDX-License-Identifier: AGPL-3.0-only

"""Command line interface ``halewise``.

Subcommands:
    serve      run the API (and the built frontend and docs) with uvicorn
    contracts  regenerate the contract artifacts in ``contracts/``
    migrate    upgrade the database schema (Alembic, all module branches)
    demo-seed  fill an empty database with fictitious demo data (docs/demo.md)
"""

import argparse
import asyncio
import os
from collections.abc import Sequence
from pathlib import Path

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="halewise", description="Halewise – training, nutrition, body weight."
    )
    parser.add_argument(
        "--config", type=Path, help="TOML configuration file (default: $HALEWISE_CONFIG or ./halewise.toml)"
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    serve = commands.add_parser("serve", help="run the API server")
    serve.add_argument("--host", help="bind address (default: settings.host)")
    serve.add_argument("--port", type=int, help="port (default: settings.port)")
    serve.add_argument("--reload", action="store_true", help="reload on code changes (development)")

    contracts = commands.add_parser("contracts", help="regenerate contracts/ (OpenAPI per module, tools)")
    contracts.add_argument("--out", type=Path, help="output directory (default: <repo>/contracts)")

    migrate = commands.add_parser("migrate", help="upgrade the database schema")
    migrate.add_argument("--revision", default="heads", help="target revision (default: heads)")

    demo = commands.add_parser("demo-seed", help="fill an empty database with fictitious demo data")
    demo.add_argument("--days", type=int, default=182, help="days of history up to today (default: 182)")
    demo.add_argument("--seed", type=int, default=141, help="random seed (default: 141)")
    demo.add_argument(
        "--if-empty", action="store_true", help="exit quietly when the database already holds data"
    )
    demo.add_argument(
        "--language", choices=("en", "de"), default="en", help="language of the app and the demo texts"
    )
    return parser


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    from halewise.core.config import CONFIG_ENV_VAR, load_settings

    if args.config is not None:
        os.environ[CONFIG_ENV_VAR] = str(args.config.resolve())  # the reloader re-reads it in a subprocess
    settings = load_settings()
    uvicorn.run(
        "halewise.app:create_app",
        factory=True,
        host=args.host or settings.host,
        port=args.port or settings.port,
        reload=args.reload,
        proxy_headers=True,
        log_level=settings.log_level,
    )
    return EXIT_OK


def _contracts(args: argparse.Namespace) -> int:
    from halewise.devtools.gen_contracts import generate

    written = generate(args.out)
    print(f"contracts: {len(written)} files written")
    return EXIT_OK


def _migrate(args: argparse.Namespace) -> int:
    from halewise.core.config import load_settings
    from halewise.core.migrations import MigrationsNotFoundError, migrate

    try:
        asyncio.run(migrate(load_settings(args.config).database_url, args.revision))
    except MigrationsNotFoundError as exc:
        print(f"halewise migrate: {exc}")
        return EXIT_USAGE
    print(f"migrate: upgraded to {args.revision}")
    return EXIT_OK


def _demo_seed(args: argparse.Namespace) -> int:
    from halewise.core.config import load_settings
    from halewise.core.logging import configure_logging
    from halewise.devtools.demo.seed import DatabaseNotEmptyError, run_demo_seed

    if not 7 <= args.days <= 730:
        print("halewise demo-seed: --days must be between 7 and 730")
        return EXIT_USAGE
    settings = load_settings(args.config)
    configure_logging("warning", settings.log_format)
    try:
        summary = asyncio.run(
            run_demo_seed(
                settings, days=args.days, seed=args.seed, if_empty=args.if_empty, language=args.language
            )
        )
    except DatabaseNotEmptyError as exc:
        print(f"halewise demo-seed: {exc}. Use a fresh database (see docs/demo.md).")
        return EXIT_FAILED
    if summary is None:
        print("demo-seed: the database already holds data - nothing to do")
        return EXIT_OK
    print("demo-seed: done")
    for line in summary.lines():
        print(f"  {line}")
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = _build_parser().parse_args(argv)
    match args.command:
        case "serve":
            return _serve(args)
        case "contracts":
            return _contracts(args)
        case "migrate":
            return _migrate(args)
        case "demo-seed":
            return _demo_seed(args)
        case _:  # pragma: no cover - argparse rejects unknown commands
            return EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
