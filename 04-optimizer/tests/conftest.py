import os
import sys
from pathlib import Path

# Set before any project import so tests can never reach a real database.
os.environ["database_url"] = "postgresql+psycopg2://none:none@127.0.0.1:1/none"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
