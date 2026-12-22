# Apply migrations/*.sql in filename order, once each.
# Usage: python migrate.py

from pathlib import Path

from sqlalchemy import text

from db.engine import engine

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def migrate() -> list[str]:
    """Apply pending migrations, each in its own transaction. Returns the applied filenames."""
    with engine.begin() as conn:
        conn.execute(text(
            "create table if not exists public.schema_migrations ("
            "filename text primary key, applied_at timestamptz default now())"
        ))
        done = set(conn.execute(text("select filename from public.schema_migrations")).scalars())

    applied = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name in done:
            print(f"skip    {path.name} (already applied)")
            continue
        with engine.begin() as conn:
            # no_parameters: the file is run as written, so '%' is not read as a placeholder
            conn.exec_driver_sql(path.read_text(), execution_options={"no_parameters": True})
            conn.execute(
                text("insert into public.schema_migrations (filename) values (:filename)"),
                {"filename": path.name},
            )
        print(f"applied {path.name}")
        applied.append(path.name)

    print(f"{len(applied)} migration(s) applied.")
    return applied


if __name__ == "__main__":
    migrate()   # any error propagates: traceback and a non-zero exit code
