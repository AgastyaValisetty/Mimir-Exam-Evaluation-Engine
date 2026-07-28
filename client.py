import os
import time
import requests
from tqdm import tqdm
from dotenv import load_dotenv

load_dotenv()

# ─── Config ────────────────────────────────────────────────
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:5000")
CHUNK_SIZE_MB = int(os.getenv("CHUNK_SIZE_MB", "100"))
CHUNK_SIZE = CHUNK_SIZE_MB * 1024 * 1024

# Replace this with your ZIP file path
ZIP_FILE_PATH = "./25MT1306E.zip"
# ───────────────────────────────────────────────────────────


def upload_with_progress():
    file_size = os.path.getsize(ZIP_FILE_PATH)
    filename = os.path.basename(ZIP_FILE_PATH)
    total_chunks = max(1, (file_size + CHUNK_SIZE - 1) // CHUNK_SIZE)

    print(f"📦 Uploading: {filename} ({file_size / (1024*1024):.2f} MB) in {total_chunks} chunk(s)")
    print(f"🔗 Endpoint: {API_BASE_URL}/upload-chunk/")
    start = time.time()

    with tqdm(total=file_size, unit="B", unit_scale=True, desc="Uploading") as pbar:
        with open(ZIP_FILE_PATH, "rb") as f:
            for i in range(total_chunks):
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break

                files = {"file": (filename, chunk, "application/zip")}
                data = {
                    "filename": filename,
                    "chunk_index": str(i),
                    "total_chunks": str(total_chunks),
                }

                resp = requests.post(f"{API_BASE_URL}/upload-chunk/", data=data, files=files)
                resp.raise_for_status()

                pbar.update(len(chunk))

    elapsed = max(time.time() - start, 0.001)
    speed = (file_size / (1024 * 1024)) / elapsed

    print(f"\n✅ Done — {elapsed:.2f}s at {speed:.2f} MB/s")


if __name__ == "__main__":
    if not os.path.exists(ZIP_FILE_PATH):
        print(f"❌ File not found: {ZIP_FILE_PATH}")
        print("   Place a ZIP file there or update ZIP_FILE_PATH in the script.")
    else:
        upload_with_progress()