import os
import sys
from pathlib import Path

# No test touches a database.
os.environ["database_url"] = "postgresql+psycopg2://none:none@127.0.0.1:1/none"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
