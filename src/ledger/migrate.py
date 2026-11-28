from pathlib import Path
import psycopg
from ledger.config import MIGRATIONS_DIR, get_conninfo

def apply_migrations(conninfo: str, migrations_dir: Path) -> None:
    sql_files = sorted(migrations_dir.glob("*.sql"))

    with psycopg.connect(conninfo) as conn:
        with conn.transaction():
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    filename TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )

        rows = conn.execute("SELECT filename FROM schema_migrations;").fetchall()
        applied = {row[0] for row in rows}

        for path in sql_files:
            if path.name in applied:
                continue

            sql_text = path.read_text(encoding="utf-8")

            with conn.transaction():
                conn.execute(sql_text)
                conn.execute(
                    """
                    INSERT INTO schema_migrations (filename)
                    VALUES (%s);
                    """,
                    (path.name,),
                )


if __name__ == "__main__":
    apply_migrations(get_conninfo(), MIGRATIONS_DIR)