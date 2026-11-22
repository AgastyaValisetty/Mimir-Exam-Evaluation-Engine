"""
One-time seed script: creates a test user and an admin user.
Run:  python -m backend.seed
"""
import bcrypt
try:
    from .database import get_db, init_db
except (ImportError, ValueError):
    from database import get_db, init_db


def _insert(username: str, password: str, force_reset: int, is_admin: int):
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO users (username, password_hash, force_reset, is_admin)
               VALUES (?, ?, ?, ?)""",
            (username, hashed.decode(), force_reset, is_admin),
        )
        conn.commit()
        print(f"[seed] Created '{username}' (admin={is_admin}, force_reset={force_reset})")
    except Exception as e:
        print(f"[seed] '{username}': {e}")
    finally:
        conn.close()


def seed():
    init_db()
    _insert("test_user", "123456", force_reset=1, is_admin=0)
    _insert("admin", "admin123", force_reset=0, is_admin=1)


if __name__ == "__main__":
    seed()