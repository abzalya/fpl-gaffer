import os
import sys
from pathlib import Path

# No test touches a database: port 1 refuses the connection.
os.environ["database_url"] = "postgresql+psycopg2://none:none@127.0.0.1:1/none"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

# main first: it imports 05-api's `db` package before 04-optimizer (which has one too) is on the path
from main import app
from db.queries import load_gameweeks, load_players


@pytest.fixture(autouse=True)
def clear_caches():
    load_players.clear()
    load_gameweeks.clear()
    yield
    load_players.clear()
    load_gameweeks.clear()


@pytest.fixture
def client():
    return TestClient(app)
