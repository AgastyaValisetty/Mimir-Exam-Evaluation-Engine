#!/usr/bin/env bash
# ─── Server setup script ───────────────────────────────────────
# Run ONCE on your server after uploading the backend folder:
#   bash setup.sh
#
set -euo pipefail

echo "============================================================"
echo "  Mimir Evaluator Setup (JarvisLabs / Ubuntu / Debian)"
echo "============================================================"

# 1. System packages (Redis, curl, tmux)
echo "==> [1/4] Installing system dependencies (Redis, curl, tmux) …"
if command -v apt-get &>/dev/null; then
    apt-get update -y
    apt-get install -y redis-server curl tmux
elif command -v yum &>/dev/null; then
    yum install -y redis curl tmux
fi

# 2. Start Redis service
echo "==> [2/4] Starting Redis service …"
service redis-server start 2>/dev/null || redis-server --daemonize yes 2>/dev/null || true
if redis-cli ping &>/dev/null; then
    echo "    ✅ Redis is up and running (PONG)"
else
    echo "    ⚠️ Could not ping Redis, starting daemonized fallback …"
    redis-server --daemonize yes || true
fi

# 3. Check / Install cloudflared
echo "==> [3/4] Checking cloudflared …"
if command -v cloudflared &>/dev/null; then
    echo "    ✅ cloudflared already installed at $(which cloudflared)"
else
    echo "    Downloading cloudflared to /usr/local/bin/cloudflared …"
    curl -L --output /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
    chmod +x /usr/local/bin/cloudflared
    echo "    ✅ cloudflared installed successfully."
fi

# 4. Python dependencies
echo "==> [4/4] Installing Python requirements …"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
pip install -r "${SCRIPT_DIR}/requirements.txt" --upgrade

# 5. Seed database (if needed)
echo "==> Seeding initial user accounts (if not already seeded) …"
cd "${SCRIPT_DIR}"
python seed.py 2>/dev/null || python -m backend.seed 2>/dev/null || true

echo ""
echo "============================================================"
echo "  🎉 Setup complete!"
echo "  Next steps:"
echo "    1) Start LLMs:    bash llm.sh"
echo "    2) Clear slate:   python purge.py"
echo "    3) Run backend:   python run_backend.py"
echo "============================================================"
