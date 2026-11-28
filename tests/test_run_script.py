"""Проверки последовательности запуска в run.sh без запуска Docker в тестах."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN_SCRIPT = (ROOT / "run.sh").read_text(encoding="utf-8")
COMPOSE_FILE = (ROOT / "web/docker-compose.yml").read_text(encoding="utf-8")


def _line_with(text: str) -> int:
    """Возвращает номер строки (с нуля), где встречается искомый фрагмент."""
    return next(
        index for index, line in enumerate(RUN_SCRIPT.splitlines()) if text in line
    )


def test_run_script_starts_compose_postgres_before_waiting_and_migrating() -> None:
    """run.sh поднимает postgres, ждёт pg_isready и только потом применяет миграции."""
    compose_up = "docker compose -f web/docker-compose.yml up -d postgres"
    wait_call = "if ! wait_for_compose_postgres; then"
    migrate_call = "    run_migrations"

    assert compose_up in RUN_SCRIPT
    assert "pg_isready -U" in RUN_SCRIPT
    assert _line_with(compose_up) < _line_with(wait_call) < _line_with(migrate_call)


def test_run_script_supports_local_postgres_and_friendly_errors() -> None:
    """Без Docker скрипт проверяет локальный PostgreSQL и объясняет, что делать."""
    assert "pg_isready -h localhost -p 5432" in RUN_SCRIPT
    assert "systemctl start postgresql" in RUN_SCRIPT
    assert "Ошибка:" in RUN_SCRIPT
    assert "Traceback" not in RUN_SCRIPT


def test_database_url_uses_localhost_on_host_and_service_name_in_compose() -> None:
    """Хост использует localhost, контейнер backend — имя сервиса postgres."""
    assert "fairsplit:fairsplit@localhost:5432/fairsplit" in RUN_SCRIPT
    assert (
        "postgresql+psycopg://fairsplit:fairsplit@postgres:5432/fairsplit"
        in COMPOSE_FILE
    )
    assert '"5432:5432"' in COMPOSE_FILE
