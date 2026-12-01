"""`risk-radar` CLI: init-db, doctor, usage and domain errors."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

import risk_radar.cli as cli
from risk_radar.cli import main
from risk_radar.core.config import Settings


@pytest.fixture(autouse=True)
def _no_global_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the process-wide logging configuration untouched by CLI runs."""
    monkeypatch.setattr(cli, "configure_logging", lambda *args, **kwargs: None)


def _file_settings(settings: Settings, tmp_path: Path) -> Settings:
    """Return settings using a SQLite file and an unreachable Neo4j."""
    mysql = settings.mysql.model_copy(update={"url": f"sqlite:///{tmp_path / 'rr.db'}"})
    neo4j = settings.neo4j.model_copy(
        update={"uri": "bolt://127.0.0.1:1", "connection_timeout_seconds": 1.0}
    )
    return settings.model_copy(update={"mysql": mysql, "neo4j": neo4j})


def test_init_db_creates_schema(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """init-db creates the tables and exits 0; running it twice is harmless."""
    file_settings = _file_settings(settings, tmp_path)
    assert main(["init-db"], settings=file_settings) == 0
    assert main(["init-db"], settings=file_settings) == 0
    assert "database schema ready" in capsys.readouterr().out
    engine = create_engine(file_settings.mysql.url)
    tables = set(inspect(engine).get_table_names())
    engine.dispose()
    assert {"incidents", "audit_log", "ingestion_runs"} <= tables


def test_doctor_prints_checks(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """doctor prints one status per dependency and exits 0 when MySQL is up."""
    file_settings = _file_settings(settings, tmp_path)
    main(["init-db"], settings=file_settings)
    capsys.readouterr()
    assert main(["doctor"], settings=file_settings) == 0
    out = capsys.readouterr().out
    assert "mysql    ok" in out
    assert "qdrant   ok" in out
    assert "neo4j    error: graph_store_error" in out
    assert "llm      disabled" in out
    assert out.rstrip().splitlines()[-1] == "ready"


@pytest.mark.parametrize(
    "argv", [[], ["bogus"], ["ingest", "--force", "extra"], ["serve", "--port", "x"]]
)
def test_usage_errors_exit_2(argv: list[str], settings: Settings) -> None:
    """Invalid command lines exit with code 2 without building a container."""
    assert main(argv, settings=settings) == 2


def test_domain_error_exits_1(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A domain error prints its message and exits 1."""
    file_settings = _file_settings(settings, tmp_path)
    main(["init-db"], settings=file_settings)
    assert main(["ingest", "--stages", "nope"], settings=file_settings) == 1
    assert "unknown pipeline stage" in capsys.readouterr().err


def test_reload_parent_logs_to_console_only(settings: Settings) -> None:
    """`serve --reload` keeps the reloader parent away from the rotating log files."""
    files_on = settings.model_copy(
        update={"log": settings.log.model_copy(update={"to_files": True})}
    )
    reload_args = cli.build_parser().parse_args(["serve", "--reload"])
    plain_args = cli.build_parser().parse_args(["serve"])
    assert cli.log_settings_for(reload_args, files_on).to_files is False
    assert cli.log_settings_for(plain_args, files_on).to_files is True
