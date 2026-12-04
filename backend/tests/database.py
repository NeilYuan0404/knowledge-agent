"""Give a test suite its own freshly migrated database, never the dev one.

pytest uses `<db>_test` and the Playwright test backend `<db>_e2e`, where `<db>`
is the database named in DATABASE_URL. Each run drops and recreates its
database, applies the migrations and seeds the superuser, as prestart does.

pytest calls `use_test_database` from conftest. Playwright starts its backend
through this module:

    python -m tests.database e2e -- fastapi run --port 8001

which resets `<db>_e2e`, then runs the command with DATABASE_URL pointing at it.
"""

import os
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import settings

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _suite_url(suffix: str) -> str:
    url = make_url(str(settings.DATABASE_URL))
    return url.set(database=f"{url.database}_{suffix}").render_as_string(
        hide_password=False
    )


def _recreate(url: str) -> None:
    """Drop and create the database at `url`, connecting through the dev one."""
    name = make_url(url).database
    maintenance = create_engine(
        str(settings.DATABASE_URL), isolation_level="AUTOCOMMIT"
    )
    with maintenance.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    maintenance.dispose()


def _migrate_and_seed() -> None:
    """Migrate and seed the database settings.DATABASE_URL now names."""
    from sqlmodel import Session

    from app.core.db import engine, init_db

    config = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    config.set_main_option("script_location", os.path.join(BACKEND_DIR, "app/alembic"))
    command.upgrade(config, "head")
    with Session(engine) as session:
        init_db(session)


def use_test_database(suffix: str) -> str:
    """Point this process at a fresh `<db>_<suffix>` database; return its URL.

    Must run before anything imports app.core.db, whose engine reads
    settings.DATABASE_URL once, at import.
    """
    if "app.core.db" in sys.modules:
        raise RuntimeError("app.core.db was imported before the test database was set")
    url = _suite_url(suffix)
    _recreate(url)
    settings.DATABASE_URL = url  # type: ignore[assignment]
    _migrate_and_seed()
    return url


def main(argv: list[str]) -> None:
    if len(argv) < 3 or argv[1] != "--":
        sys.exit("usage: python -m tests.database <suffix> -- <command> [args...]")
    suffix, cmd = argv[0], argv[2:]
    url = use_test_database(suffix)
    os.execvpe(cmd[0], cmd, {**os.environ, "DATABASE_URL": url})


if __name__ == "__main__":
    main(sys.argv[1:])
