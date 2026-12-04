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
import subprocess
import sys

from pydantic import PostgresDsn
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
    """Drop and create the database at `url`.

    Connects to the server's built-in `postgres` database, so this works
    whether or not the dev database exists.
    """
    target = make_url(url)
    name = target.database
    maintenance = create_engine(
        target.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    with maintenance.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    maintenance.dispose()


def _migrate(url: str) -> None:
    """Apply the migrations to `url`.

    In a subprocess: alembic's env.py configures logging from alembic.ini,
    which would disable the loggers already created in this process.
    """
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": url},
        check=True,
    )


def use_test_database(suffix: str) -> str:
    """Point this process at a fresh `<db>_<suffix>` database; return its URL.

    Must run before anything imports app.core.db, whose engine reads
    settings.DATABASE_URL once, at import.
    """
    if "app.core.db" in sys.modules:
        raise RuntimeError("app.core.db was imported before the test database was set")
    url = _suite_url(suffix)
    _recreate(url)
    _migrate(url)
    settings.DATABASE_URL = PostgresDsn(url)

    from sqlmodel import Session

    from app.core.db import engine, init_db

    with Session(engine) as session:
        init_db(session)
    return url


def main(argv: list[str]) -> None:
    if len(argv) < 3 or argv[1] != "--":
        sys.exit("usage: python -m tests.database <suffix> -- <command> [args...]")
    suffix, cmd = argv[0], argv[2:]
    url = use_test_database(suffix)
    os.execvpe(cmd[0], cmd, {**os.environ, "DATABASE_URL": url})


if __name__ == "__main__":
    main(sys.argv[1:])
