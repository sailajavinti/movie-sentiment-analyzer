"""Copy users and reviews from the local SQLite file into PostgreSQL.

Set DATABASE_URL, then run from the project root:
    python -m scripts.migrate_sqlite_to_postgres

The SQLite file is opened read-only. The copy is one transaction, keeps all IDs
and password hashes, and refuses to run if the target already has data.
"""

import sqlite3
import sys

from backend import database

TABLES = {
    "users": ["id", "full_name", "email", "password", "created_at"],
    "reviews": ["id", "user_id", "movie_id", "movie_title", "rating",
                "review_text", "created_at"],
}


def migrate(source_path=None):
    if not database.database_url():
        raise SystemExit("Set DATABASE_URL to your Neon connection string first.")
    path = (source_path or database.DATABASE_PATH).resolve()
    if not path.is_file():
        raise SystemExit(f"No SQLite database found at {path}")

    source = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    database.create_tables()
    target = database.get_connection()
    try:
        cursor = target.cursor()
        cursor.execute("LOCK TABLE users, reviews IN EXCLUSIVE MODE")
        for table in TABLES:
            if cursor.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]:
                raise SystemExit(f"Stopped: '{table}' already has data. Nothing copied.")

        counts = {}
        for table, columns in TABLES.items():
            names = ", ".join(columns)
            rows = source.execute(f"SELECT {names} FROM {table} ORDER BY id").fetchall()
            marks = ", ".join("?" * len(columns))
            for row in rows:
                cursor.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", row)
            # New rows must continue after the highest copied ID.
            cursor.execute(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                f"COALESCE(MAX(id), 0) + 1, false) FROM {table}")
            copied = cursor.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
            if copied != len(rows):
                raise SystemExit(f"Count mismatch in {table}. Nothing copied.")
            counts[table] = copied
        target.commit()
        return counts
    finally:
        target.close()
        source.close()


if __name__ == "__main__":
    for name, count in migrate().items():
        print(f"Copied {count} {name}.")
    sys.exit(0)
