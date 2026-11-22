import bcrypt
import jwt
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Depends, Header
from pydantic import BaseModel

from .database import get_db, init_db
from .config import JWT_SECRET, JWT_EXPIRY_HOURS

init_db()

router = APIRouter(prefix="/auth", tags=["auth"])

# ─── Schemas ───────────────────────────────────────────────

class LoginRequest(BaseModel):
    username: str
    password: str


class ResetPasswordRequest(BaseModel):
    new_password: str


class CreateUserRequest(BaseModel):
    username: str
    password: str


class DeleteUserRequest(BaseModel):
    username: str


class UpdateSettingsRequest(BaseModel):
    download_dir: str | None = None


# ─── Token helpers ─────────────────────────────────────────

def create_token(user_id: int, username: str, is_admin: bool) -> str:
    payload = {
        "user_id": user_id,
        "username": username,
        "is_admin": is_admin,
        "exp": datetime.utcnow() + timedelta(hours=JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def get_current_user(authorization: str = Header(None)):
    """FastAPI dependency — extracts and validates the Bearer token."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid token")
    token = authorization.split(" ", 1)[1]
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


def require_admin(user: dict = Depends(get_current_user)):
    """FastAPI dependency — ensures the user is an admin."""
    if not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


# ─── Public routes ─────────────────────────────────────────

@router.post("/login")
def login(req: LoginRequest):
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM users WHERE username = ?", (req.username,)
    ).fetchone()
    conn.close()

    if not row or not bcrypt.checkpw(
        req.password.encode(), row["password_hash"].encode()
    ):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_token(row["id"], row["username"], bool(row["is_admin"]))
    return {
        "token": token,
        "force_reset": bool(row["force_reset"]),
        "is_admin": bool(row["is_admin"]),
    }


@router.get("/me")
def get_me(user: dict = Depends(get_current_user)):
    """Return current user info from DB."""
    conn = get_db()
    row = conn.execute(
        "SELECT id, username, force_reset, is_admin, created_at, download_dir FROM users WHERE id = ?",
        (user["user_id"],),
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "id": row["id"],
        "username": row["username"],
        "force_reset": bool(row["force_reset"]),
        "is_admin": bool(row["is_admin"]),
        "created_at": row["created_at"],
        "download_dir": row["download_dir"] or "",
    }


@router.patch("/me/settings")
def update_settings(
    req: UpdateSettingsRequest,
    user: dict = Depends(get_current_user),
):
    """Update user settings (e.g. download directory)."""
    updates = {}
    if req.download_dir is not None:
        updates["download_dir"] = req.download_dir

    if not updates:
        raise HTTPException(status_code=400, detail="No settings to update")

    set_clause = ", ".join(f"{k} = ?" for k in updates)
    vals = list(updates.values()) + [user["user_id"]]

    conn = get_db()
    conn.execute(
        f"UPDATE users SET {set_clause}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        vals,
    )
    conn.commit()
    conn.close()

    return {"status": "ok", **updates}


@router.post("/refresh")
def refresh_token(user: dict = Depends(get_current_user)):
    """Issue a new token for the current user."""
    token = create_token(user["user_id"], user["username"], user.get("is_admin", False))
    return {"token": token}


@router.post("/reset-password")
def reset_password(
    req: ResetPasswordRequest,
    user: dict = Depends(get_current_user),
):
    if len(req.new_password) < 6:
        raise HTTPException(
            status_code=400, detail="Password must be at least 6 characters"
        )

    hashed = bcrypt.hashpw(req.new_password.encode(), bcrypt.gensalt())

    conn = get_db()
    conn.execute(
        """UPDATE users
           SET password_hash = ?, force_reset = 0, updated_at = CURRENT_TIMESTAMP
           WHERE id = ?""",
        (hashed.decode(), user["user_id"]),
    )
    conn.commit()
    conn.close()

    token = create_token(user["user_id"], user["username"], user.get("is_admin", False))
    return {"token": token, "message": "Password reset successful"}


# ─── Admin-only routes ─────────────────────────────────────

@router.post("/admin/create-user")
def admin_create_user(
    req: CreateUserRequest,
    admin: dict = Depends(require_admin),
):
    if len(req.username) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters")
    if len(req.password) < 4:
        raise HTTPException(status_code=400, detail="Password must be at least 4 characters")

    hashed = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt())

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (username, password_hash, force_reset) VALUES (?, ?, 1)",
            (req.username, hashed.decode()),
        )
        conn.commit()
        return {"status": "ok", "username": req.username, "force_reset": True}
    except Exception as e:
        raise HTTPException(status_code=409, detail=f"User '{req.username}' already exists")
    finally:
        conn.close()


@router.post("/admin/delete-user")
def admin_delete_user(
    req: DeleteUserRequest,
    admin: dict = Depends(require_admin),
):
    conn = get_db()
    cursor = conn.execute("DELETE FROM users WHERE username = ?", (req.username,))
    conn.commit()
    deleted = cursor.rowcount
    conn.close()

    if deleted == 0:
        raise HTTPException(status_code=404, detail=f"User '{req.username}' not found")
    return {"status": "ok", "deleted": req.username}


@router.get("/admin/users")
def admin_list_users(admin: dict = Depends(require_admin)):
    conn = get_db()
    rows = conn.execute(
        "SELECT id, username, force_reset, is_admin, created_at FROM users ORDER BY id"
    ).fetchall()
    conn.close()
    return {
        "users": [
            {
                "id": r["id"],
                "username": r["username"],
                "force_reset": bool(r["force_reset"]),
                "is_admin": bool(r["is_admin"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }