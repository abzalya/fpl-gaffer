import os
import sys
from pathlib import Path

# Set before any project import: tests must never reach the database named in .env.
os.environ["database_url"] = "postgresql+psycopg2://none:none@127.0.0.1:1/none"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402


@pytest.fixture
def db_conn():
    """A connection to a scratch database inside a transaction that is always rolled back."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            name = conn.execute(text("select current_database()")).scalar()
            if not name.endswith("_scratch"):
                pytest.fail(f"refusing to test against database {name!r}: the name must end in _scratch")
            try:
                yield conn
            finally:
                conn.rollback()
    finally:
        engine.dispose()
