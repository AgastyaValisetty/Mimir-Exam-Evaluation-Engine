import os
from pathlib import Path
from dotenv import load_dotenv

# Load env.conf from the backend directory first, then fall back to .env in CWD.
# Note: env.conf (no leading dot) is used because some HPC filesystems
# (e.g. Lenovo LiCO / Singularity) reject dotfiles on upload.
_env_path = Path(__file__).parent / "env.conf"
load_dotenv(_env_path)
load_dotenv()  # CWD fallback — won't override already-set vars

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:5000")
SERVER_PORT = int(os.getenv("SERVER_PORT", "5000"))
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")
CHUNK_SIZE_MB = int(os.getenv("CHUNK_SIZE_MB", "100"))
CHUNK_SIZE = CHUNK_SIZE_MB * 1024 * 1024

# ─── Auth ──────────────────────────────────────────────────
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-in-production")
JWT_EXPIRY_HOURS = int(os.getenv("JWT_EXPIRY_HOURS", "24"))

# ─── Cloudflare Tunnel ────────────────────────────────────
CLOUDFLARE_TUNNEL = os.getenv("CLOUDFLARE_TUNNEL", "true").lower() in ("1", "true", "yes")
CLOUDFLARE_BINARY = os.getenv("CLOUDFLARE_BINARY", "cloudflared")