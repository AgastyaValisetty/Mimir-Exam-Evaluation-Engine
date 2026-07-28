#!/usr/bin/env bash
# ─── Server setup script ───────────────────────────────────────
# Run ONCE on your server after uploading the backend/ folder.
#
#   cd backend/
#   chmod +x setup.sh && ./setup.sh
#
set -euo pipefail

echo "==> Installing Python dependencies …"
pip install -r requirements.txt --upgrade

echo "==> Checking cloudflared …"
if command -v cloudflared &>/dev/null; then
    echo "    cloudflared found at $(which cloudflared)"
else
    echo "    NOT FOUND. Install it manually:"
    echo "    https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"
fi

echo ""
echo "============================================"
echo "  Setup complete!"
echo "  To start the server:"
echo "    python run_backend.py"
echo "============================================"