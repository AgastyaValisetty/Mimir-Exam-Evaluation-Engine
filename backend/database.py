import sqlite3
from pathlib import Path

# DB file lives next to this module: backend/users.db
DB_PATH = Path(__file__).parent / "users.db"


def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            username    TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            force_reset INTEGER DEFAULT 0,
            is_admin    INTEGER DEFAULT 0,
            created_at  TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at  TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_id      TEXT NOT NULL,
            filename     TEXT NOT NULL,
            status       TEXT DEFAULT 'pending',
            progress     INTEGER DEFAULT 0,
            created_by   TEXT NOT NULL,
            created_at   TEXT DEFAULT CURRENT_TIMESTAMP,
            started_at   TEXT,
            completed_at TEXT,
            upload_path  TEXT,
            error_msg    TEXT
        )
    """)
    conn.commit()
    conn.close()
    migrate_db()


def migrate_db():
    """Add missing columns for databases created before schema changes."""
    conn = get_db()

    # Users table migrations
    existing_users = [row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()]
    if "is_admin" not in existing_users:
        conn.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0")
        conn.commit()
        print("[migrate] DB migration: added is_admin column")

    # Jobs table migrations
    existing_jobs = [row[1] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()]
    if existing_jobs and "error_msg" not in existing_jobs:
        conn.execute("ALTER TABLE jobs ADD COLUMN error_msg TEXT")
        conn.commit()
        print("[migrate] DB migration: added error_msg column to jobs")

    if existing_jobs and "step" not in existing_jobs:
        conn.execute("ALTER TABLE jobs ADD COLUMN step TEXT DEFAULT 'pending'")
        conn.commit()
        print("[migrate] DB migration: added step column to jobs")

    if existing_jobs and "output_dir" not in existing_jobs:
        conn.execute("ALTER TABLE jobs ADD COLUMN output_dir TEXT")
        conn.commit()
        print("[migrate] DB migration: added output_dir column to jobs")

    if existing_jobs and "choice_info" not in existing_jobs:
        conn.execute("ALTER TABLE jobs ADD COLUMN choice_info TEXT DEFAULT '{\"rules\": []}'")
        conn.commit()
        print("[migrate] DB migration: added choice_info column to jobs")

    # Users table: download_dir preference
    if existing_users and "download_dir" not in existing_users:
        conn.execute("ALTER TABLE users ADD COLUMN download_dir TEXT DEFAULT ''")
        conn.commit()
        print("[migrate] DB migration: added download_dir column to users")

    conn.close()
