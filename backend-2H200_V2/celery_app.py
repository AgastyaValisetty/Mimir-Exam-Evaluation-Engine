import os
import platform
from celery import Celery

celery_app = Celery(
    "exam_worker",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/0",
    # Explicitly tell Celery where to find tasks
    include=["backend.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_ignore_result=False,
)

# Default to eager mode so the server works without Redis on any platform.
# All tasks run inline in the server process — no separate worker needed.
# Set CELERY_EAGER=0 and have Redis running for real async workers:
#   celery -A backend.celery_app worker --pool=solo --loglevel=info
_eager = os.getenv("CELERY_EAGER", "1")
if _eager == "1":
    celery_app.conf.update(task_always_eager=True, task_eager_propagates=True)
    if platform.system() == "Windows":
        print("[celery] Running in EAGER mode (tasks run inline). Set CELERY_EAGER=0 for a real worker.")