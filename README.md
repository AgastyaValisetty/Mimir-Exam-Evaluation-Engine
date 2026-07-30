# Mimir Exam Evaluation Engine

> **Wisdom in evaluation.** Grade 200 handwritten answer scripts while you drink chai — ~1 sec/script, ~₹3/script GPU cost.

Mimir is an end-to-end automated exam evaluation pipeline that takes a ZIP of handwritten answer PDFs, transcribes them via OCR (Qwen-VL), generates a rubric from the answer key (Gemma), grades every script (Gemma), applies choice-rule logic (pick-N / OR-groups), and emits per-script JSON + a master CSV — all orchestrated through a modern React + FastAPI UI with real-time WebSocket progress.

---

## 🎯 Key Features

| Feature | Details |
|---------|---------|
| **Chunked Upload** | 2 MB chunks → resilient on campus WiFi, 100 MB+ ZIPs |
| **Choice Rules UI** | Visual editor for *Pick N from list* and *OR groups* (internal choice) |
| **Real-time Progress** | WebSocket (Redis pub/sub) → live stage bars, no polling needed |
| **On-prem / Air-gapped** | Runs on single VM with vLLM; optional Cloudflare Tunnel for remote access |
| **GPU-efficient** | Warm-up request locks APC cache → 360 concurrent reqs saturates A100/H100 |
| **Cost** | ~1 sec/script on A100 80GB → ~₹3/script (marginal GPU) |
| **Output** | `master.csv` + per-script JSON (`score`, `max_score`, `questions[]` with `counted` flags) |
| **Retry / Resume** | Failed jobs retry from failed step; queue processes FIFO |

---

## 🏗 Architecture

```
┌─────────────┐     ┌─────────────┐     ┌──────────────────┐
│  React UI   │────▶│  FastAPI    │────▶│  SQLite (jobs)   │
│  (TanStack) │     │  + Celery   │     │  + Redis (pub/sub)│
└─────────────┘     └──────┬──────┘     └──────────────────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
         ┌─────────┐  ┌─────────┐  ┌─────────┐
         │ Qwen-VL │  │ Gemma   │  │ Gemma   │
         │ :8080   │  │ :8000   │  │ :8000   │
         │(OCR)    │  │(Rubric) │  │(Grade)  │
         └─────────┘  └─────────┘  └─────────┘
                           │
                    ┌──────┴──────┐
                    ▼             ▼
              ┌─────────┐   ┌─────────┐
              │ Parse   │   │ Choice  │
              │ + CSV   │   │ Logic   │
              └─────────┘   └─────────┘
```

**Pipeline (6 stages, sequential per job, FIFO queue):**

1. **Unzip** → extract PDFs, detect answer key (`*key*`, `*answer*`, `*rubric*`, `*solution*`)
2. **Transcribe** → PDF → images (PyMuPDF, multiprocessing) → Qwen-VL OCR (360-way async)
3. **Rubric** → Answer key PDF → Gemma → structured `rubric.json`
4. **Choice Extract (optional)** → Question Paper PDF → Gemma → `choices.json` (pick-N / OR-groups)
5. **Evaluate** → Transcriptions + Rubric → Gemma → `*_graded.txt` + `master.csv` (raw scores)
6. **Parse + Choice Logic** → `*_graded.txt` → per-script JSON + final `master.csv` with `counted` flags applied

---

## 🚀 Quick Start (Dev)

### Prerequisites
- Python 3.11+, Node 20+, Redis 7+
- GPU with vLLM-compatible CUDA (A100/H100 recommended)
- vLLM servers running:
  - Qwen-VL on `localhost:8080` (`Qwen/Qwen3-VL-30B-A3B-Instruct`)
  - Gemma on `localhost:8000` (`google/gemma-4-31B-it`)

### Backend
```bash
cd backend
cp env.conf.example env.conf   # edit SERVER_PORT, UPLOAD_DIR, JWT_SECRET
pip install -r requirements.txt
python -m backend.run_backend  # starts FastAPI on :5000
# Or with Celery worker (production):
# celery -A backend.celery_app worker --pool=solo --loglevel=info
```

### Frontend
```bash
cd Frontend
npm install
npm run dev   # Vite on :5173, proxies /api → :5000
```

### Environment Variables (backend/env.conf)
```ini
API_BASE_URL=http://localhost:5000
SERVER_PORT=5000
UPLOAD_DIR=./uploads
CHUNK_SIZE_MB=2
JWT_SECRET=change-me-in-prod
JWT_EXPIRY_HOURS=24
CELERY_EAGER=1        # 0 = real worker, 1 = inline (dev)
CLOUDFLARE_TUNNEL=true
```

---

## 📦 Deployment (Production)

### Single VM (Recommended for Pilot)
```bash
# 1. GPU drivers + Docker + NVIDIA Container Toolkit
# 2. Start vLLM servers (2 containers, 1 GPU each or tensor-parallel)
docker run --gpus all -p 8080:8000 vllm/qwen-vl:latest ...
docker run --gpus all -p 8000:8000 vllm/gemma:latest ...

# 3. Redis
docker run -d -p 6379:6379 redis:7

# 4. Backend (systemd / Docker Compose)
#    Set CELERY_EAGER=0, run celery worker + beat separately

# 5. Frontend build → Nginx static + proxy_pass /api /ws
```

### Kubernetes (Scale)
- Deploy vLLM as `Deployment` with `nvidia.com/gpu` resources
- Celery workers as `Deployment` with `prefetch=1`, HPA on queue depth
- Redis → `StatefulSet` or managed (ElastiCache)
- Ingress + cert-manager for TLS

---

## 🖥️ UI Walkthrough

| Page | Route | Purpose |
|------|-------|---------|
| **Login** | `/login` | JWT auth, force-reset redirect |
| **Dashboard** | `/` | Stats cards + recent jobs table → upload shortcut |
| **Upload** | `/upload` | Drag-drop ZIP, Exam ID, **Choice Rules Editor** (visual pick-N / OR-groups) |
| **Jobs** | `/jobs` | Filterable, searchable table of all jobs |
| **Job Detail** | `/jobs/:id` | Live pipeline bars (WebSocket), logs, download ZIP, retry |
| **Admin** | `/admin` | User CRUD (admin only) |
| **Profile** | `/profile` | Theme toggle, download directory preference |

**Choice Rules Editor** (`ChoiceRulesEditor.tsx`) supports:
- **Pick N from**: "Answer any 3 of {21,22,23,24,25}" → keeps top-N scored
- **OR Groups**: "Choose between Group A {3A,3B} and Group B {4A,4B}" → keeps highest-scoring group
- Validation: duplicate QIDs, label uniqueness, N ≤ pool size, max 50 rules

---

## 🔌 API Reference (Key Endpoints)

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/auth/login` | ❌ | Returns `{access_token, user}` |
| `POST` | `/auth/refresh` | ✅ | Rotate access token |
| `POST` | `/upload-chunk/` | ✅ | Multipart chunk upload (2 MB) |
| `GET`  | `/jobs` | ✅ | List jobs (filter: `status`, `q`, `limit`, `offset`) |
| `GET`  | `/jobs/:id` | ✅ | Job detail + progress |
| `GET`  | `/jobs/:id/download` | ✅ | Stream result ZIP |
| `POST` | `/jobs/:id/retry` | ✅ | Re-queue from start |
| `WS`   | `/ws/:id` | ✅ | Real-time progress (`{step, progress, status}`) |
| `GET`  | `/admin/users` | ✅ (admin) | List users |
| `POST` | `/admin/users` | ✅ (admin) | Create faculty account |
| `DELETE` | `/admin/users/:username` | ✅ (admin) | Delete user |

*Full OpenAPI spec at `/docs` (Swagger UI) when running.*

---

## 🗃️ Database Schema (SQLite)

```sql
-- users
id, username, password_hash, force_reset, is_admin, created_at, updated_at, download_dir

-- jobs
id, exam_id, filename, status, progress, step,
created_by, created_at, started_at, completed_at,
upload_path, output_dir, error_msg, choice_info (JSON)
```

Migrations run automatically on startup (`database.py:migrate_db()`).

---

## ⚙️ Configuration Knobs

| Setting | File | Default | Notes |
|---------|------|---------|-------|
| `QWEN_PORT` | `evaluator.py` | 8080 | OCR model |
| `GEMMA_PORT` | `evaluator.py` | 8000 | Rubric + Grading |
| `CONCURRENCY` | `job_queue.py` → tasks | 360 | Async semaphore (tune to GPU VRAM) |
| `CHUNK_SIZE` | `config.py` | 2 MB | Upload chunk |
| `CELERY_EAGER` | env | 1 | 0 = real worker |
| `REDIS_DB` | `websocket_manager.py` | 1 | Pub/sub DB |

---

## 💰 Cost Model (Estimate)

| Component | Spec | Hourly (₹) | Scripts/hr | ₹/script |
|-----------|------|------------|------------|---------|
| GPU (A100 80GB) | 1× on-demand | ~300 | 3,600 | 000 (1s ea) | 0.08 |
| GPU (H100) | 1× on-demand | ~600 | 5, 000 | 0.12 |
| **典型 Pilot (A100)** | | | | **~₹3–5** |

*Excludes dev/infra; marginal GPU cost only. 10× cheaper than TA grading.*

---

## 🧪 Testing the Pipeline (Standalone)

```python
from backend.evaluator import run_pipeline

run_pipeline(
    zip_path="samples/exam_batch_1.zip",
    output_base="./outputs",
    concurrency=360,
    qwen_port=8080,
    gemma_port=8000,
    choices={"rules": [{"type": "pick_n", "n": 3, "from": ["21","22","23","24","25"]}]}
)
```

Outputs appear under `outputs/exam_batch_1/`:
```
exam_batch_1/
├── _extracted/
├── pics/
├── transcriptions/
├── graded/
│   ├── rubric.json
│   ├── choices.json
│   └── *_graded.txt
└── exam_batch_1_output_json/
    ├── *.json
    └── master.csv
```

---

## 🛡️ Security Notes

- JWT (HS256) with 24h expiry, rotaterefresh endpoint
- Passwords: bcrypt (via `passlib`)
- Upload path namespaced by username → no cross-user file access
- Admin-only routes guarded by `is_admin` claim
- CORS locked to frontend origin in prod
- **No secrets in repo** — use `env.conf` (gitignored)

---

## 🤝 Contributing

1. Fork → feature branch → PR
2. Lint: `ruff check backend && npm run lint --prefix Frontend`
3. Type-check: `mypy backend && npx tsc --noEmit --project Frontend/tsconfig.json`
4. Tests: `pytest backend/tests` (add tests for new evaluator logic)

---

## 📄 License

MIT — see `LICENSE` (to be added). Core evaluator (`backend/evaluator.py`) is reusable standalone.

---

## 👤 Author

**Agastya Valisetty** — [valisettyagastya00@gmail.com](mailto:valisettyagastya00@gmail.com)

Built for Mimir — Wisdom in Evaluation.