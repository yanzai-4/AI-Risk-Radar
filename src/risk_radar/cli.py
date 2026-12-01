"""`risk-radar` command line: init-db, ingest, serve, doctor."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence

from risk_radar import __version__
from risk_radar.container import Container
from risk_radar.core.config import LogSettings, Settings, get_settings
from risk_radar.core.context import bind_context
from risk_radar.core.errors import RiskRadarError
from risk_radar.core.logging import configure_logging, get_logger, kv
from risk_radar.pipeline import PipelineReport

_logger = get_logger(__name__)

EXIT_OK = 0
EXIT_DOMAIN_ERROR = 1
EXIT_USAGE = 2


class _Parser(argparse.ArgumentParser):
    """ArgumentParser that raises instead of exiting, so `main` controls the exit code."""

    def error(self, message: str) -> None:  # type: ignore[override]
        """Print usage and the message, then signal a usage error."""
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise _UsageError(message)


class _UsageError(Exception):
    """Invalid command line."""


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser with every subcommand."""
    parser = _Parser(prog="risk-radar", description="AI Risk Radar backend tools.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    sub.add_parser("init-db", help="create the database schema (idempotent)")
    ingest = sub.add_parser("ingest", help="run the ingestion pipeline")
    ingest.add_argument("--snapshot", help="14-digit snapshot id (default: configured one)")
    ingest.add_argument("--stages", help="comma-separated stage names (default: all)")
    ingest.add_argument("--force", action="store_true", help="re-run stages that would skip")
    serve = sub.add_parser("serve", help="run the HTTP API with uvicorn")
    serve.add_argument("--host", help="bind address (default: settings)")
    serve.add_argument("--port", type=int, help="port (default: settings)")
    serve.add_argument("--reload", action="store_true", help="auto-reload on code changes")
    sub.add_parser("doctor", help="check every dependency, like GET /ready")
    return parser


def format_report(report: PipelineReport) -> str:
    """Render a pipeline report as a fixed-width table."""
    lines = [
        f"pipeline run {report.pipeline_run_id} (snapshot {report.snapshot_id})",
        f"{'stage':<16} {'status':<10} {'duration_ms':>12}",
    ]
    for outcome in report.outcomes:
        lines.append(f"{outcome.stage:<16} {outcome.status.value:<10} {outcome.duration_ms:>12.1f}")
    return "\n".join(lines)


def _init_db(container: Container, args: argparse.Namespace) -> int:
    """Create the schema."""
    container.db.create_schema()
    print("database schema ready")
    return EXIT_OK


def _ingest(container: Container, args: argparse.Namespace) -> int:
    """Run the ingestion pipeline and print its report."""
    snapshot_id = args.snapshot or container.settings.snapshot.id
    only = None
    if args.stages:
        only = [name.strip() for name in args.stages.split(",") if name.strip()]
    report = container.pipeline.run(snapshot_id, only=only, force=args.force)
    print(format_report(report))
    return EXIT_OK


def _serve(container: Container, args: argparse.Namespace) -> int:
    """Run uvicorn with the app factory (the server builds its own container)."""
    import uvicorn

    api = container.settings.api
    uvicorn.run(
        "risk_radar.api.app:create_app",
        factory=True,
        host=args.host or api.host,
        port=args.port or api.port,
        reload=args.reload,
        log_config=None,
    )
    return EXIT_OK


def _doctor(container: Container, args: argparse.Namespace) -> int:
    """Print the readiness checks; exit 1 when MySQL is unreachable."""
    report = container.readiness()
    for name, status in report.checks.items():
        print(f"{name:<8} {status}")
    print(f"{'model':<8} {report.active_model_version or '-'}")
    print(f"{'data':<8} {report.data_version or '-'}")
    print("ready" if report.ready else "not ready")
    return EXIT_OK if report.ready else EXIT_DOMAIN_ERROR


_COMMANDS: dict[str, Callable[[Container, argparse.Namespace], int]] = {
    "init-db": _init_db,
    "ingest": _ingest,
    "serve": _serve,
    "doctor": _doctor,
}


def log_settings_for(args: argparse.Namespace, settings: Settings) -> LogSettings:
    """Return the log settings of this process.

    With `serve --reload` this process is only the reloader parent; the worker process configures
    file logging itself, so the parent logs to the console only and never opens the rotating files.
    """
    if args.command == "serve" and args.reload:
        return settings.log.model_copy(update={"to_files": False})
    return settings.log


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    container_factory: Callable[[Settings], Container] = Container,
) -> int:
    """Run the CLI and return its exit code (0 ok, 1 domain error, 2 usage error)."""
    try:
        args = build_parser().parse_args(argv)
    except _UsageError:
        return EXIT_USAGE
    except SystemExit as exc:  # --help / --version
        return int(exc.code or 0)
    settings = settings or get_settings()
    # One log-file pair per command: `serve` (the API) and a concurrent `ingest` or `doctor` run
    # in different processes and must not rotate the same file on Windows.
    label = "api" if args.command == "serve" else f"cli-{args.command}"
    configure_logging(
        log_settings_for(args, settings), settings.paths.logs_dir, process_label=label
    )
    container = container_factory(settings)
    try:
        with bind_context(actor="cli"):
            return _COMMANDS[args.command](container, args)
    except RiskRadarError as exc:
        print(f"error: {exc.message} ({exc.code.value})", file=sys.stderr)
        _logger.error(
            "command failed",
            exc_info=True,
            extra=kv(command=args.command, code=exc.code.value, details=exc.details),
        )
        return EXIT_DOMAIN_ERROR
    finally:
        container.close()


__all__ = ["build_parser", "format_report", "main"]
