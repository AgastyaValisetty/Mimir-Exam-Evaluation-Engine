import traceback
import sys
import os
os.chdir("D:/Work/claude_tests/exam_test")

from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)

# Login
r = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
print(f"Login: {r.status_code}")
token = r.json()["token"]

# Upload
try:
    r = client.post(
        "/upload-chunk/",
        data={
            "filename": "test_upload.txt",
            "exam_id": "CS101-TEST",
            "chunk_index": "0",
            "total_chunks": "1",
        },
        files={"file": ("test_upload.txt", b"test content", "application/octet-stream")},
        headers={"Authorization": f"Bearer {token}"},
    )
    print(f"Upload: {r.status_code}")
    print(f"Response: {r.text[:500]}")
except Exception as e:
    print(f"Exception: {e}")
    traceback.print_exc()