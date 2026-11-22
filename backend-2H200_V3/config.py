import os
from pathlib import Path

# Load env.conf from the backend directory first, then fall back to .env in CWD.
_env_path = Path(__file__).parent / "env.conf"
try:
    from dotenv import load_dotenv
    load_dotenv(_env_path)
    load_dotenv()  # CWD fallback — won't override already-set vars
except ImportError:
    # Graceful parser fallback if python-dotenv is missing
    if _env_path.is_file():
        with open(_env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())

SERVER_PORT = int(os.getenv("SERVER_PORT", "3000"))
PUBLIC_IP = os.getenv("PUBLIC_IP", "217.18.55.145").strip()
API_BASE_URL = os.getenv("API_BASE_URL", f"http://{PUBLIC_IP}:{SERVER_PORT}")
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")
CHUNK_SIZE_MB = int(os.getenv("CHUNK_SIZE_MB", "10"))
CHUNK_SIZE = CHUNK_SIZE_MB * 1024 * 1024

# ─── Auth ──────────────────────────────────────────────────
JWT_SECRET = os.getenv("JWT_SECRET", "mimir-exam-evaluation-engine-super-secret-key-32chars")
JWT_EXPIRY_HOURS = int(os.getenv("JWT_EXPIRY_HOURS", "24"))

# ─── Public IP / Cloudflare Tunnel ────────────────────────
CLOUDFLARE_TUNNEL = os.getenv("CLOUDFLARE_TUNNEL", "false").lower() in ("1", "true", "yes")
CLOUDFLARE_BINARY = os.getenv("CLOUDFLARE_BINARY", "cloudflared")

# ─── Concurrency ───────────────────────────────────────────
OCR_CONCURRENCY = int(os.getenv("OCR_CONCURRENCY", "360"))
GRADING_CONCURRENCY = int(os.getenv("GRADING_CONCURRENCY", "360"))


def resolve_public_ip() -> str:
    """Return configured PUBLIC_IP or auto-detect public IPv4."""
    if PUBLIC_IP:
        return PUBLIC_IP
    try:
        import requests
        for url in ("https://api.ipify.org", "https://ifconfig.me/ip", "https://icanhazip.com"):
            try:
                r = requests.get(url, timeout=2.0)
                if r.status_code == 200 and r.text.strip():
                    return r.text.strip()
            except Exception:
                pass
    except ImportError:
        pass
    return "217.18.55.145"
