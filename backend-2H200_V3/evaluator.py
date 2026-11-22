"""
evaluator.py — Full exam evaluation pipeline.

All logic merged from exam_util.py + sequential.py into one self-contained file.

Pipeline:
  1. Unzip student answer PDFs
  2. Transcribe (OCR) PDFs via Qwen VL on port 8080
  3. Generate rubric from answer key via Gemma on port 8000
  4. Evaluate (grade) transcriptions via Gemma on port 8000
  5. Parse graded outputs into structured JSONs + master.csv

Output structure under outputs/:
    {zip_name}/
        {zip_name}_output_json/       ← per-booklet JSONs + master.csv
        transcriptions/               ← OCR transcription .txt files
        graded/                       ← graded .txt files + rubric.json
        pics/                         ← converted PDF page images
"""

import asyncio
import base64
import csv
import glob
import json
import os
import re
import shutil
import subprocess
import zipfile
import time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed

import aiofiles
import httpx
import numpy as np
import fitz  # PyMuPDF
from pypdf import PdfReader
from openai import AsyncOpenAI
from tqdm.asyncio import tqdm

# =============================================================================
# ASYNC HELPER — run a coroutine safely from a sync context
# =============================================================================

def _run_async(coro):
    """Run a coroutine from a sync context, handling the 'loop already running' case.

    - No loop running → standard asyncio.run()
    - Loop already running (e.g. eager Celery + uvloop) → run in a separate
      thread with its own event loop so it never clashes.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    # A loop is already running — use a throwaway thread + its own loop
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


# =============================================================================
# PORTS
# =============================================================================
QWEN_PORT = 8080       # Transcription / OCR
GEMMA_PORT = 8000      # Rubric generation & Evaluation / grading

# =============================================================================
# SERVER AVAILABILITY CHECK
# =============================================================================

async def _check_server_async(port: int, host: str = "127.0.0.1", timeout: float = 5.0) -> bool:
    """Check if an LLM server (OpenAI-compatible /v1) is listening on host:port."""
    for target in [host, "127.0.0.1", "localhost"]:
        url = f"http://{target}:{port}/v1/models"
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(url)
                if resp.status_code == 200:
                    return True
        except (httpx.ConnectError, httpx.TimeoutException, httpx.RemoteProtocolError, Exception):
            pass
    return False


async def _wait_for_server_ready(port: int, model_name: str, max_retries: int = 6, delay: float = 5.0) -> bool:
    """Poll for up to max_retries * delay seconds to allow model to finish loading."""
    for attempt in range(1, max_retries + 1):
        if await _check_server_async(port):
            return True
        if attempt < max_retries:
            print(f"⏳ Waiting for {model_name} on port {port} to be ready... (check {attempt}/{max_retries})")
            await asyncio.sleep(delay)
    return False


def _server_available(port: int, host: str = "127.0.0.1", timeout: float = 5.0) -> bool:
    """Synchronous wrapper for server check."""
    return _run_async(_check_server_async(port, host, timeout))


# =============================================================================
# DUMMY OUTPUT HELPERS (when LLM server is unavailable)
# =============================================================================

def _produce_dummy_transcriptions(pics_out_dir: str, transcript_out_dir: str, progress_callback=None):
    """Write placeholder transcription files for each student folder."""
    student_folders = sorted([
        f for f in os.listdir(pics_out_dir)
        if os.path.isdir(os.path.join(pics_out_dir, f))
    ])
    for idx, folder in enumerate(student_folders):
        image_files = sorted([
            f for f in os.listdir(os.path.join(pics_out_dir, folder))
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
        ])
        out_path = os.path.join(transcript_out_dir, f"{folder}_transcription.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(f"=== DUMMY TRANSCRIPTION FOR SCRIPT: {folder} ===\n\n")
            f.write("[LLM server was unreachable — dummy transcription below]\n\n")
            for img in image_files:
                page = os.path.splitext(img)[0]
                f.write(f"{'='*50}\n--- PAGE: {page} ---\n{'='*50}\n\n")
                f.write(f"This is a placeholder transcription for page {page}.\n")
                f.write("The Qwen VL OCR server was not available on the configured port.\n\n")
        print(f"  [dummy] Wrote {out_path} ({len(image_files)} pages)")
        if progress_callback:
            progress_callback(idx + 1, len(student_folders))

    print(f"\n  → {len(student_folders)} dummy transcription file(s) written.")


def _produce_dummy_rubric(output_directory: str):
    """Write a stub rubric.json so the pipeline can continue."""
    rubric_path = os.path.join(output_directory, "rubric.json")
    dummy = {
        "rubric_version": "1.0",
        "note": "Dummy rubric — Gemma server was unreachable.",
        "questions": {},
    }
    with open(rubric_path, "w", encoding="utf-8") as f:
        json.dump(dummy, f, indent=2)
    print(f"  [dummy] Wrote stub {rubric_path}")


def _produce_dummy_evaluations(transcript_out_dir: str, output_directory: str, progress_callback=None):
    """Write a dummy graded file for each transcription so parsing can proceed."""
    scripts = sorted(glob.glob(os.path.join(transcript_out_dir, "*_transcription.txt")))
    if not scripts:
        print("  [dummy] No transcriptions found to grade.")
        return

    for idx, filepath in enumerate(scripts):
        booklet = os.path.basename(filepath).replace("_transcription.txt", "")
        out_path = os.path.join(output_directory, f"{booklet}_graded.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(f"TOTAL SCORE: 0/50\n\n")
            f.write("No evaluation performed — Gemma grading server was unreachable.\n")
        print(f"  [dummy] Wrote {out_path}")
        if progress_callback:
            progress_callback(idx + 1, len(scripts))
    print(f"  → {len(scripts)} dummy graded file(s) written.")


# =============================================================================
# ZIP EXTRACTION
# =============================================================================

def unzip_pdfs(zip_path, extract_to, progress_callback=None):
    """
    Extract a zip file and locate PDFs + optional answer key.
    Uses fast native system unzip when available, with zipfile.extractall fallback.

    Args:
        zip_path: Path to the uploaded zip file.
        extract_to: Directory to extract into (created if missing).

    Returns:
        dict with:
            pdf_dir: str — directory containing extracted PDFs
            key_file: str | None — path to answer key PDF if found
            pdf_files: list[str] — all PDF paths found
    """
    zip_path = Path(zip_path)
    extract_to = Path(extract_to)
    extract_to.mkdir(parents=True, exist_ok=True)

    print(f"[unzip] Extracting {zip_path.name} → {extract_to}")
    t0 = time.time()
    extracted = False

    # 1. Try native C unzip first if available (Linux / JarvisLabs) — near instantaneous (< 0.5s)
    unzip_cmd = shutil.which("unzip")
    if unzip_cmd:
        try:
            print(f"[unzip] Using fast native system unzip: {unzip_cmd}")
            res = subprocess.run(
                [unzip_cmd, "-q", "-o", str(zip_path), "-d", str(extract_to)],
                capture_output=True,
                text=True,
            )
            if res.returncode == 0:
                extracted = True
            else:
                print(f"[unzip] Native unzip exited with code {res.returncode}, falling back to python zipfile.")
        except Exception as e:
            print(f"[unzip] Native unzip failed ({e}), falling back to python zipfile.")

    # 2. Batch extractall fallback
    if not extracted:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_to)

    if progress_callback:
        progress_callback(1, 1)

    print(f"[unzip] Extraction finished in {time.time() - t0:.2f}s")

    # Find all PDFs recursively in the extracted folder
    pdf_files = sorted(extract_to.rglob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError(f"No PDFs found in extracted zip: {extract_to}")

    print(f"[unzip] Found {len(pdf_files)} PDF(s)")

    # Look for an answer key PDF (heuristic naming)
    key_file = None
    key_candidates = ["key", "answer_key", "answerkey", "rubric", "solution", "soln"]
    for pdf in pdf_files:
        stem = pdf.stem.lower().replace(" ", "_").replace("-", "_")
        if any(kw in stem for kw in key_candidates):
            key_file = str(pdf)
            print(f"[unzip] Identified answer key: {pdf.name}")
            break

    return {
        "pdf_dir": str(extract_to),
        "key_file": key_file,
        "pdf_files": [str(p) for p in pdf_files],
    }

# =============================================================================
# HELPER FUNCTIONS: PDF to Image (CPU Bound — multiprocessing)
# =============================================================================

def _process_pdf(pdf_path_str, output_base_dir, zoom=1, ink_threshold=180, min_ink_pixels=1150):
    """Worker function to convert a single PDF into optimized grayscale JPEGs."""
    pdf_path = Path(pdf_path_str)
    pdf_output_dir = Path(output_base_dir) / pdf_path.stem
    pdf_output_dir.mkdir(parents=True, exist_ok=True)

    kept = 0
    skipped = 0

    with fitz.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf, start=1):
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
            ink_pixels = np.sum(arr < ink_threshold)

            if page_num == 1 or ink_pixels >= min_ink_pixels:
                output_file = pdf_output_dir / f"{page_num}.jpg"
                pix.save(str(output_file), "jpeg", jpg_quality=85)
                kept += 1
            else:
                skipped += 1

    return pdf_path.name, kept, skipped


def _convert_pdfs_to_images(pdf_dir, pics_out_dir):
    """Handles the multiprocessing pool for PDF conversion."""
    pdf_dir_path = Path(pdf_dir)
    Path(pics_out_dir).mkdir(parents=True, exist_ok=True)
    pdf_files = list(pdf_dir_path.glob("*.pdf"))

    max_workers = min(os.cpu_count() or 4, 20)
    print(f"🔥 Found {len(pdf_files)} PDFs. Firing up {max_workers} CPU workers for conversion...")

    total_kept, total_skipped = 0, 0
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(_process_pdf, str(f), pics_out_dir) for f in pdf_files]
        for future in as_completed(futures):
            pdf_name, kept, skipped = future.result()
            total_kept += kept
            total_skipped += skipped

    print(f"✅ Conversion complete. Kept: {total_kept} | Skipped: {total_skipped}\n")

# =============================================================================
# HELPER FUNCTIONS: Async OCR / Transcription
# =============================================================================

async def _encode_image_async(image_path):
    async with aiofiles.open(image_path, "rb") as image_file:
        content = await image_file.read()
        return base64.b64encode(content).decode("utf-8")


def _natural_sort_key(s):
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", s)]


async def _transcribe_page(client, image_path, sys_prompt, semaphore, model="Qwen/Qwen3-VL-30B-A3B-Instruct"):
    async with semaphore:
        base64_image = await _encode_image_async(image_path)
        messages = [
            {"role": "system", "content": sys_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}},
                    {"type": "text", "text": "Transcribe this page."},
                ],
            },
        ]
        response = await client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=2500,
            temperature=0.0,
        )
        return response.choices[0].message.content


async def _process_page_wrapper(client, filename, img_path, sys_prompt, semaphore):
    try:
        raw_text = await _transcribe_page(client, img_path, sys_prompt, semaphore)
        clean_text = re.sub(r"\$\$\s*\\text\s*\{\s*(.*?)\s*\}\s*\$\$", r"\1", raw_text)
        clean_text = re.sub(r"\$\s*\\text\s*\{\s*(.*?)\s*\}\s*\$", r"\1", clean_text)
        clean_text = re.sub(r"(?<=\b[A-Za-z]) (?=[A-Za-z]\b)", "", clean_text)
        return filename, clean_text, None
    except Exception as e:
        msg = str(e)
        if len(msg) > 200 or "<!DOCTYPE" in msg:
            return filename, None, "Qwen Not Loaded — server returned error"
        return filename, None, msg


async def _process_student_folder(client, folder_name, base_dir, output_dir, sys_prompt, semaphore):
    folder_path = os.path.join(base_dir, folder_name)
    output_file = os.path.join(output_dir, f"{folder_name}_transcription.txt")

    valid_extensions = (".png", ".jpg", ".jpeg", ".webp")
    image_files = [f for f in os.listdir(folder_path) if f.lower().endswith(valid_extensions)]
    image_files.sort(key=_natural_sort_key)

    if not image_files:
        return folder_name, 0

    async with aiofiles.open(output_file, "w", encoding="utf-8") as f:
        await f.write(f"=== TRANSCRIPTION FOR SCRIPT: {folder_name} ===\n\n")

    tasks = [
        _process_page_wrapper(client, fname, os.path.join(folder_path, fname), sys_prompt, semaphore)
        for fname in image_files
    ]
    results = await asyncio.gather(*tasks)

    async with aiofiles.open(output_file, "a", encoding="utf-8") as f:
        for filename, clean_text, error in results:
            if error:
                await f.write(f"\n[ERROR processing {filename}: {error}]\n\n")
            else:
                await f.write(f"{'='*50}\n--- PAGE: {filename} ---\n{'='*50}\n\n{clean_text.strip()}\n\n\n")

    return folder_name, len(image_files)

# =============================================================================
# TRANSCRIBE — PDF → Images → OCR via Qwen on port 8080
# =============================================================================

async def transcribe(pdf_dir, pics_out_dir, transcript_out_dir, sys_prompt,
                     concurrency=360, port=QWEN_PORT, progress_callback=None):
    """
    1. Converts PDFs to images via multiprocessing.
    2. Runs async OCR using Qwen on localhost:{port}.

    Port defaults to QWEN_PORT (8080).

    If the LLM server is unreachable on the given port, waits 5 seconds
    and produces dummy transcription placeholders instead of crashing.
    """
    _convert_pdfs_to_images(pdf_dir, pics_out_dir)

    os.makedirs(transcript_out_dir, exist_ok=True)

    # ── Check if the LLM server is available ────────────────────────────────
    print(f"⏳ Checking Qwen OCR server on 127.0.0.1:{port}...")
    available = await _wait_for_server_ready(port, "Qwen OCR", max_retries=12, delay=5.0)
    if not available:
        raise RuntimeError(
            f"❌ Qwen OCR server on port {port} is unreachable after 60s! "
            f"Transcription halted. Please check logs/qwen.log or run 'curl http://127.0.0.1:{port}/v1/models'."
        )

    custom_http_client = httpx.AsyncClient(
        limits=httpx.Limits(max_connections=max(500, concurrency + 100), max_keepalive_connections=max(500, concurrency + 100)),
        timeout=httpx.Timeout(600.0),
    )

    client = AsyncOpenAI(
        base_url=f"http://127.0.0.1:{port}/v1",
        api_key="token-is-ignored-by-vllm",
        http_client=custom_http_client,
    )

    subfolders = [f for f in os.listdir(pics_out_dir) if os.path.isdir(os.path.join(pics_out_dir, f))]
    subfolders.sort(key=_natural_sort_key)

    print(f"🚀 Ignition! Firing up {len(subfolders)} concurrent student OCR scripts... (Qwen @ port {port})")
    semaphore = asyncio.Semaphore(concurrency)

    tasks = [
        _process_student_folder(client, folder, pics_out_dir, transcript_out_dir, sys_prompt, semaphore)
        for folder in subfolders
    ]

    # Track per-folder completion for progress callback
    completed = 0
    results = []
    for coro in tqdm(asyncio.as_completed(tasks), total=len(tasks), desc="Folders Processed"):
        result = await coro
        results.append(result)
        completed += 1
        if progress_callback:
            progress_callback(completed, len(tasks))

    total_pages = sum(count for _, count in results)
    print(f"\n✅ Transcriptions done! Processed {len(subfolders)} folders ({total_pages} total pages).")


def transcribe_sync(pdf_dir, pics_out_dir, transcript_out_dir, sys_prompt,
                    concurrency=360, port=QWEN_PORT, progress_callback=None):
    """Synchronous wrapper for Celery tasks."""
    _run_async(transcribe(pdf_dir, pics_out_dir, transcript_out_dir, sys_prompt,
                          concurrency, port, progress_callback))

# =============================================================================
# RUBRIC — Extract text from answer key PDF → JSON rubric via Gemma on port 8000
# =============================================================================

async def rubric(key_file_location, output_directory, port=GEMMA_PORT, progress_callback=None):
    """
    Extracts text from a PDF key and generates a structured JSON rubric
    using Gemma on localhost:{port}.

    Port defaults to GEMMA_PORT (8000).

    If the LLM server is unreachable on the given port, waits 5 seconds
    and writes a stub rubric.json instead of crashing.
    """
    os.makedirs(output_directory, exist_ok=True)
    rubric_file = os.path.join(output_directory, "rubric.json")

    # ── Check if the LLM server is available ────────────────────────────────
    print(f"⏳ Checking Gemma server on 127.0.0.1:{port}...")
    available = await _wait_for_server_ready(port, "Gemma", max_retries=12, delay=5.0)
    if not available:
        raise RuntimeError(
            f"❌ Gemma grading server on port {port} is unreachable after 60s! "
            f"Rubric generation halted. Please check logs/gemma.log or run 'curl http://127.0.0.1:{port}/v1/models'."
        )

    # Fast PDF text extraction via PyMuPDF (fitz)
    try:
        doc = fitz.open(key_file_location)
        pdf_content = "\n".join([page.get_text() for page in doc])
        doc.close()
    except Exception as e:
        print(f"[rubric] fitz extraction failed ({e}), falling back to PdfReader...")
        reader = PdfReader(key_file_location)
        pdf_content = "\n".join([page.extract_text() or "" for page in reader.pages])

    if progress_callback:
        progress_callback(1, 2)  # PDF extracted

    client = AsyncOpenAI(base_url=f"http://127.0.0.1:{port}/v1", api_key="token-is-ignored-by-vllm")

    system_prompt_json = """You are an expert exam evaluation AI. Your ONLY job is to convert a raw exam answer key into a concise, accurate JSON grading rubric.

Output MUST be a valid JSON object matching EXACTLY this schema:
{
  "rubric_version": "1.0",
  "questions": {
    "1A": {
      "total_marks": 2,
      "solution": "Concise correct answer or key formula/derivation",
      "criteria": "Mark breakdown (e.g., 1 mark for correct method, 1 mark for final value)"
    }
  }
}

RULES:
1. Output ONLY valid JSON. No markdown code blocks, no intros, no commentary.
2. Include ALL questions and sub-questions present in the answer key.
3. Use plain QIDs matching the key (e.g. "1A", "1B", "2", "3"). Do not prefix with 'Q'.
4. Ensure 'total_marks' is a numeric value (int or float).
5. Keep solutions and criteria concise and factual to enable fast, accurate grading.
"""

    print(f"⏳ Generating rubric.json... (Gemma @ port {port})")
    response = await client.chat.completions.create(
        model="google/gemma-4-31B-it",
        messages=[
            {"role": "system", "content": system_prompt_json},
            {"role": "user", "content": f"Convert this answer key to JSON:\n\n{pdf_content}"},
        ],
        temperature=0.0,
        response_format={"type": "json_object"},
        max_tokens=2500,
    )

    raw_content = response.choices[0].message.content.strip()
    match = re.search(r"\{.*\}", raw_content, re.DOTALL)
    json_text = match.group(0) if match else raw_content

    # Validate and write clean formatted JSON
    try:
        parsed = json.loads(json_text)
        with open(rubric_file, "w", encoding="utf-8") as f:
            json.dump(parsed, f, indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        with open(rubric_file, "w", encoding="utf-8") as f:
            f.write(json_text)

    if progress_callback:
        progress_callback(2, 2)
    print(f"🎉 Rubric saved to {rubric_file}")


def rubric_sync(key_file_location, output_directory, port=GEMMA_PORT, progress_callback=None):
    """Synchronous wrapper for Celery tasks."""
    _run_async(rubric(key_file_location, output_directory, port, progress_callback))


# =============================================================================
# CHOICE EXTRACT — Extract pick_n / or_groups rules from Question Paper PDF via Gemma
# =============================================================================

async def choice_extract(key_file_location: str, output_directory: str, port: int = GEMMA_PORT, progress_callback=None):
    """
    Extracts choice rules from the Question Paper PDF.

    Args:
        key_file_location: Path to the QP PDF, or a directory to search for qp.pdf
        output_directory: Directory to write choices.json
        port: Gemma server port (default 8000)

    If key_file_location is a directory, searches for qp.pdf inside it.
    If LLM server unavailable, writes empty rules [] (no choice constraints).
    """
    os.makedirs(output_directory, exist_ok=True)
    choices_file = os.path.join(output_directory, "choices.json")

    # ── Resolve QP path ────────────────────────────────────────────────────────
    qp_path = key_file_location
    if os.path.isdir(key_file_location):
        # Search for qp.pdf in the directory
        for root, dirs, files in os.walk(key_file_location):
            if "qp.pdf" in files:
                qp_path = os.path.join(root, "qp.pdf")
                break

    if not qp_path or not os.path.isfile(qp_path):
        print(f"⚠️  Question paper not found. Writing empty choices.")
        with open(choices_file, "w", encoding="utf-8") as f:
            json.dump({"rules": []}, f)
        if progress_callback:
            progress_callback(1, 1)
        return

    # ── Check if the LLM server is available ────────────────────────────────
    print(f"⏳ Checking Gemma server on 127.0.0.1:{port}...")
    available = await _wait_for_server_ready(port, "Gemma", max_retries=12, delay=5.0)
    if not available:
        raise RuntimeError(
            f"❌ Gemma server on port {port} is unreachable after 60s! "
            f"Choice extraction halted. Please check logs/gemma.log or run 'curl http://127.0.0.1:{port}/v1/models'."
        )

    # ── Extract text from QP PDF via PyMuPDF (fitz) ─────────────────────────
    try:
        doc = fitz.open(qp_path)
        pdf_content = "\n".join([page.get_text() for page in doc])
        doc.close()
    except Exception as e:
        print(f"[choice_extract] fitz extraction failed ({e}), falling back to PdfReader...")
        reader = PdfReader(qp_path)
        pdf_content = "\n".join([page.extract_text() or "" for page in reader.pages])

    if progress_callback:
        progress_callback(1, 3)

    system_prompt_choices = """You are an expert data extraction AI. Your ONLY job is to analyze a raw exam question paper and extract the structural choice rules (e.g., 'Answer any 3 of the following', 'Internal choice between A and B').

You must output the extracted rules matching EXACTLY this JSON schema:
{
    "rules": [
        {"type": "pick_n", "n": 3, "from": ["21", "22", "23", "24", "25"]},
        {"type": "or_groups", "groups": [
            {"label": "A", "qids": ["3A", "3B"]},
            {"label": "B", "qids": ["4A", "4B"]}
        ]}
    ]
}

RULES:
0. DO NOT USE ONLY THE SECTION OR THE MAIN QUESTION NUMBER, EXAMPLE-> if choice is between 3A-3B and 4A-4B do not say choice between 3 and 4
1. Output ONLY valid JSON. No markdown formatting, no intro, no outro, no yapping.
2. Identify "pick_n" rules where students must select 'n' questions from a larger list.
3. Identify "or_groups" (internal choices) where students must choose between distinct groups of sub-questions (e.g., Question 3 OR Question 4).
4. Dynamically determine the exact question IDs (qids) based on the provided question paper text.
5. ALWAYS KEEP THE QUESTION FORMATTING PLAIN DONT OUTPUT anything like Q23, Q25, 3.A, 3.B only output 3B, 22, 25, 23 etc.
"""

    print(f"⏳ Extracting choice rules from QP... (Gemma @ port {port})")
    client = AsyncOpenAI(base_url=f"http://127.0.0.1:{port}/v1", api_key="token-is-ignored-by-vllm")
    response = await client.chat.completions.create(
        model="google/gemma-4-31B-it",
        messages=[
            {"role": "system", "content": system_prompt_choices},
            {"role": "user", "content": f"Extract the choice rules from this question paper into JSON:\n\n{pdf_content}"}
        ],
        temperature=0.0,
        response_format={"type": "json_object"},
        max_tokens=1500,
    )

    if progress_callback:
        progress_callback(2, 3)

    # ── Clean and save output ───────────────────────────────────────────────
    raw_content = response.choices[0].message.content.strip()
    match = re.search(r"\{.*\}", raw_content, re.DOTALL)
    json_text = match.group(0) if match else raw_content

    try:
        parsed = json.loads(json_text)
        with open(choices_file, "w", encoding="utf-8") as f:
            json.dump(parsed, f, indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        with open(choices_file, "w", encoding="utf-8") as f:
            f.write(json_text)

    if progress_callback:
        progress_callback(3, 3)
    print(f"🎉 Choices saved to {choices_file}")


def choice_extract_sync(key_file_location: str, output_directory: str, port: int = GEMMA_PORT, progress_callback=None):
    """Synchronous wrapper for Celery tasks."""
    _run_async(choice_extract(key_file_location, output_directory, port, progress_callback))


# =============================================================================
# EVALUATE — Grade all transcriptions via Gemma on port 8000
# =============================================================================

async def _grade_script(client, filepath, output_dir, sys_prompt, semaphore):
    async with semaphore:
        booklet_number = os.path.basename(filepath).replace("_transcription.txt", "")
        with open(filepath, "r", encoding="utf-8") as f:
            student_script = f.read()

        response = await client.chat.completions.create(
            model="google/gemma-4-31B-it",
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": f"Grade this script:\n\n{student_script}"},
            ],
            temperature=0.1,
        )

        output = response.choices[0].message.content.strip()
        scores = re.findall(r"allotted:\s*([0-9.]+)", output, re.IGNORECASE)
        total = sum(float(s) for s in scores if s.replace(".", "", 1).isdigit())

        with open(os.path.join(output_dir, f"{booklet_number}_graded.txt"), "w", encoding="utf-8") as f:
            f.write(f"TOTAL SCORE: {total}/50\n\n{output}")
        return booklet_number, total


async def evaluate(transcriptions_directory, output_directory, grading_prompt=None,
                   concurrency=360, port=GEMMA_PORT, progress_callback=None):
    """
    Grades all transcriptions concurrently using Gemma on localhost:{port}.

    Port defaults to GEMMA_PORT (8000).
    Writes master.csv inside output_directory.

    If the LLM server is unreachable on the given port, waits 5 seconds
    and produces dummy graded files instead of crashing.
    """
    os.makedirs(output_directory, exist_ok=True)

    scripts = glob.glob(os.path.join(transcriptions_directory, "*_transcription.txt"))
    if not scripts:
        print("⚠️ No scripts found in directory.")
        return

    # ── Check if the LLM server is available ────────────────────────────────
    print(f"⏳ Checking Gemma server on 127.0.0.1:{port}...")
    available = await _wait_for_server_ready(port, "Gemma", max_retries=12, delay=5.0)
    if not available:
        raise RuntimeError(
            f"❌ Gemma grading server on port {port} is unreachable after 60s! "
            f"Evaluation halted. Please check logs/gemma.log or run 'curl http://127.0.0.1:{port}/v1/models'."
        )

    total_scripts = len(scripts)
    graded_count = 0

    def _report(n):
        nonlocal graded_count
        graded_count = n
        if progress_callback:
            progress_callback(graded_count, total_scripts)

    if grading_prompt is None:
        rubric_path = os.path.join(output_directory, "rubric.json")
        try:
            with open(rubric_path, "r", encoding="utf-8") as f:
                rubric_text = f.read()
        except FileNotFoundError:
            rubric_text = "Rubric file not found."
        grading_prompt = f"""You are a fair and pragmatic grading assistant evaluating handwritten coding exams.

Since these students wrote code on paper without an IDE, DO NOT penalize them for minor syntax errors, forgotten function names, missing colons, or slightly messy pseudocode. Grade their logical intent, algorithmic direction, and conceptual understanding.
REFER TO THE RUBRIC FOR MAXIMUM MARKS AND VALID QUESTION NUMBERS
RUBRIC:
{rubric_text}

PARTIAL CREDIT RULES (Handwritten Code Framework):
- FULL MARKS: The logic is sound, the correct concepts are used, and the expected output is understood. Do not deduct for minor syntax typos.
- SUBSTANTIAL MARKS (75-80%): The algorithmic direction is mostly correct, but there is a logical flaw or they missed a step.
- HALF MARKS (~50%): The student used the correct data structure (e.g., knew to use a dictionary or a loop) OR they successfully predicted the correct output, even if the code leading up to it is messy or relies heavily on pseudocode.
- MINIMAL MARKS (10-25%): The code is mostly wrong, but they attempted the right concept (e.g., tried to write an if/else block for conditions) or wrote down a partially correct output.
- ZERO MARKS: The question was left blank, or they completely copied the prompt without adding any original thought or logic.

INSTRUCTIONS:
Evaluate the student's answers. For EACH question attempted, output EXACTLY in the format below. Do not add any introductory text, markdown formatting, or extra words. Separate each question's block with a single blank line.

QID: [Question ID]
max_marks: [Max possible marks]
allotted: [Marks awarded]
feedback: [Maximum 2 sentences explaining the score, focusing on their logic and intent]
"""

    custom_http_client = httpx.AsyncClient(
        limits=httpx.Limits(max_connections=max(500, concurrency + 100), max_keepalive_connections=max(500, concurrency + 100)),
        timeout=httpx.Timeout(600.0),
    )

    client = AsyncOpenAI(
        base_url=f"http://127.0.0.1:{port}/v1",
        api_key="token-is-ignored-by-vllm",
        http_client=custom_http_client,
    )

    print(f"🔥 Sending warm-up request to lock APC cache... (Gemma @ port {port})")
    warmup_script = scripts[0]
    warmup_result = await _grade_script(client, warmup_script, output_directory, grading_prompt, asyncio.Semaphore(1))
    _report(1)

    print(f"🧊 Cache locked! (Script {warmup_result[0]} graded). Unleashing the remaining {total_scripts-1} scripts...")

    remaining_scripts = scripts[1:]
    semaphore = asyncio.Semaphore(concurrency)
    tasks = [_grade_script(client, s, output_directory, grading_prompt, semaphore) for s in remaining_scripts]

    results = []
    for coro in tqdm(asyncio.as_completed(tasks), total=len(tasks), desc="Scripts Graded"):
        result = await coro
        results.append(result)
        _report(graded_count + 1)

    all_results = [warmup_result] + results

    csv_path = os.path.join(output_directory, "master.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["booklet", "score"])
        writer.writerows(all_results)

    print(f"✅ Evaluation complete! master.csv saved to {csv_path}")


def evaluate_sync(transcriptions_directory, output_directory, grading_prompt=None,
                  concurrency=360, port=GEMMA_PORT, progress_callback=None):
    """Synchronous wrapper for Celery tasks."""
    _run_async(evaluate(transcriptions_directory, output_directory, grading_prompt,
                        concurrency, port, progress_callback))

# =============================================================================
# PARSE GRADED OUTPUTS — Convert graded .txt → structured JSONs + master.csv
# =============================================================================

def _parse_graded_text(filepath):
    """
    Parse a single *_graded.txt file into structured data.
    Handles duplicate QIDs by keeping only the LAST occurrence (correction blocks).
    Returns (booklet_number, total_score_max, questions_list).
    """
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    basename = os.path.basename(filepath)
    booklet_number = basename.replace("_graded.txt", "")

    total_match = re.search(r"TOTAL SCORE:\s*([0-9.]+)\s*/\s*([0-9.]+)", content)
    total_score_max = float(total_match.group(2)) if total_match else 0.0

    questions = []
    blocks = re.split(r"\n\s*\n", content.strip())
    for block in blocks:
        qid_match = re.search(r"^QID:\s*(\S+)", block, re.MULTILINE)
        if not qid_match:
            continue
        max_match = re.search(r"max_marks:\s*([0-9.]+)", block)
        allotted_match = re.search(r"allotted:\s*([0-9.]+)", block)
        feedback_match = re.search(r"feedback:\s*(.+)", block, re.DOTALL)

        q = {
            "QID": qid_match.group(1),
            "max_marks": float(max_match.group(1)) if max_match else 0.0,
            "allotted": float(allotted_match.group(1)) if allotted_match else 0.0,
            "feedback": feedback_match.group(1).strip() if feedback_match else "",
        }
        questions.append(q)

    # Deduplicate: keep only the LAST occurrence per QID
    seen = {}
    for q in questions:
        seen[q["QID"]] = q
    questions = list(seen.values())

    return booklet_number, total_score_max, questions


def _apply_choice_logic(questions, choices, rubric=None):
    """
    Apply choice rules to questions and calculate proper max marks.

    choices: a dict with a "rules" key containing a list of choice rules.
      - {"type": "pick_n", "n": 3, "from": ["21","22","23","24","25"]}
      - {"type": "or_groups", "groups": [{"label": "A", "qids": ["3A","3B"]}, ...]}

    rubric: dict with "questions" mapping QID -> {total_marks, ...}

    Returns:
        List of all questions with added 'counted' boolean field.
        Also sets max_marks from rubric for proper total_score_max calculation.
    """
    if not choices:
        for q in questions:
            q["counted"] = True
            if rubric and q["QID"] in rubric.get("questions", {}):
                q["max_marks"] = rubric["questions"][q["QID"]].get("total_marks", q["max_marks"])
        return questions

    rules = choices if isinstance(choices, list) else choices.get("rules", [])
    rubric_questions = rubric.get("questions", {}) if rubric else {}

    q_by_id = {q["QID"]: q for q in questions}

    # Track which QIDs are covered by choice rules (choice blocks)
    choice_qids = set()
    for rule in rules:
        if rule["type"] == "pick_n":
            choice_qids.update(rule["from"])
        elif rule["type"] == "or_groups":
            for group in rule["groups"]:
                choice_qids.update(group["qids"])

    # Initialize all questions as counted and set max_marks from rubric
    for q in questions:
        q["counted"] = True
        if q["QID"] in rubric_questions:
            q["max_marks"] = rubric_questions[q["QID"]].get("total_marks", q.get("max_marks", 0))

    # Process each choice rule
    for rule in rules:
        if rule["type"] == "pick_n":
            n = rule["n"]
            pool = [qid for qid in rule["from"] if qid in q_by_id]
            pool.sort(key=lambda qid: q_by_id[qid]["allotted"], reverse=True)
            to_keep = set(pool[:n])
            to_mark = set(pool[n:])
            for qid in to_mark:
                if qid in q_by_id:
                    q_by_id[qid]["counted"] = False

        elif rule["type"] == "or_groups":
            groups = rule["groups"]
            # Compute total allotted per group (only for QIDs the student attempted)
            group_scores = []
            for g in groups:
                total = sum(
                    q_by_id[qid]["allotted"]
                    for qid in g["qids"]
                    if qid in q_by_id
                )
                group_scores.append((g["label"], total, g["qids"]))

            # Pick the group with the highest total
            group_scores.sort(key=lambda x: x[1], reverse=True)
            winning_qids = set(group_scores[0][2])

            # Mark losing group QIDs as not counted
            for g_label, _, g_qids in group_scores[1:]:
                for qid in g_qids:
                    if qid in q_by_id:
                        q_by_id[qid]["counted"] = False

    # Return ALL questions (including not-counted ones) with counted flag
    return questions


def parse_graded_outputs(graded_dir, output_dir=None, choices=None, rubric=None, progress_callback=None):
    """
    Parse all *_graded.txt files in graded_dir, apply choice logic, and write
    the resulting JSON files to output_dir.

    Also writes/updates master.csv in output_dir.

    Args:
        graded_dir: Path to directory containing *_graded.txt files + rubric.json.
        output_dir: Path to write JSON files + master.csv.
        choices: A dict/list of choice rules. If None, tries to load from graded_dir/choices.json.
        rubric: Rubric dict (optional). If None, tries to load from graded_dir/rubric.json.

    Returns:
        list[dict] if output_dir is None, else None.
    """
    # Auto-load choices from choices.json if not provided.
    # Prefer choices file in the parent outputs directory (e.g. outputs/<zip_name>/choices.json)
    # but fall back to graded/choices.json for backward compatibility.
    if not choices:
        parent_choices = os.path.join(os.path.dirname(graded_dir), "choices.json")
        graded_choices = os.path.join(graded_dir, "choices.json")
        choices = None
        for choices_file in (parent_choices, graded_choices):
            if os.path.isfile(choices_file):
                try:
                    with open(choices_file, "r") as f:
                        choices = json.load(f)
                    print(f"[parse] ✅ Loaded choices from {choices_file}")
                    break
                except json.JSONDecodeError:
                    choices = None

    # Auto-load rubric from rubric.json if not provided
    if not rubric:
        rubric_file = os.path.join(graded_dir, "rubric.json")
        if os.path.isfile(rubric_file):
            try:
                with open(rubric_file, "r") as f:
                    rubric = json.load(f)
            except json.JSONDecodeError:
                rubric = None

    graded_files = sorted(glob.glob(os.path.join(graded_dir, "*_graded.txt")))
    if not graded_files:
        print("⚠️ No graded text files found.")
        return []

    results = []
    for idx, filepath in enumerate(graded_files):
        booklet_number, _, questions = _parse_graded_text(filepath)
        questions = _apply_choice_logic(questions, choices, rubric)

        # Calculate totals based on counted questions only
        total_allotted = sum(q["allotted"] for q in questions if q.get("counted", True))
        total_max = sum(q["max_marks"] for q in questions if q.get("counted", True))

        output = {
            "Booklet_Number": booklet_number,
            "total_score_allotted": total_allotted,
            "total_score_max": total_max,
            "questions": questions,
        }

        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
            out_path = os.path.join(output_dir, f"{booklet_number}.json")
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(output, f, indent=4, ensure_ascii=False)
            print(f"✅ Wrote {out_path}")

        # Always collect results so master.csv can be written below
        results.append(output)

        if progress_callback:
            progress_callback(idx + 1, len(graded_files))

    # Write master.csv in the output_json directory
    if output_dir:
        csv_path = os.path.join(output_dir, "master.csv")
        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["booklet", "score", "max_score"])
            for r in results:
                writer.writerow([r["Booklet_Number"], r["total_score_allotted"], r["total_score_max"]])
        print(f"✅ master.csv saved to {csv_path}")
        return
    else:
        return results

# =============================================================================
# APPLY CHOICE RULES TO EXISTING JSONS
# =============================================================================

def apply_choices_to_json_dir(output_json_dir: str, graded_dir: str | None = None, choices: dict | None = None, rubric: dict | None = None, progress_callback=None):
    """
    Apply choice rules to existing parsed JSON files in output_json_dir using the user's requested logic:
    - For or_groups: pick the group with highest student allotted sum; mark other groups' QIDs as counted=False.
    - For pick_n: keep the highest-n allotted QIDs; mark the rest as counted=False.
    - Compute total_score_max = sum of rubric total_marks for mandatory QIDs + sum of best-choice-group totals or top-n rubric totals for pick_n rules.
    - Overwrite JSONs in-place and rewrite master.csv.
    """
    output_json_dir = os.path.abspath(output_json_dir)
    if not os.path.isdir(output_json_dir):
        raise FileNotFoundError(f"Parsed output JSON directory not found: {output_json_dir}")

    # Load choices if not provided
    if not choices:
        # Try outputs_root/choices.json (one level up from *_output_json), then graded/choices.json
        outputs_root = os.path.dirname(output_json_dir)
        parent_choices = os.path.join(outputs_root, "choices.json")
        graded_choices = None
        if graded_dir:
            graded_choices = os.path.join(graded_dir, "choices.json")
        else:
            graded_choices = os.path.join(outputs_root, "graded", "choices.json")

        for choices_file in (parent_choices, graded_choices):
            if choices_file and os.path.isfile(choices_file):
                try:
                    with open(choices_file, "r", encoding="utf-8") as f:
                        choices = json.load(f)
                    print(f"[apply_choices] ✅ Loaded choices from {choices_file}")
                    break
                except json.JSONDecodeError:
                    choices = None

    # Load rubric if not provided
    rubric_map = {}
    if rubric:
        rubric_map = rubric.get("questions", {})
    elif graded_dir:
        rubric_file = os.path.join(graded_dir, "rubric.json")
        if os.path.isfile(rubric_file):
            try:
                with open(rubric_file, "r", encoding="utf-8") as f:
                    rubric = json.load(f)
                rubric_map = rubric.get("questions", {})
                print(f"[apply_choices] ✅ Loaded rubric from {rubric_file}")
            except json.JSONDecodeError:
                rubric_map = {}

    json_files = sorted(glob.glob(os.path.join(output_json_dir, "*.json")))
    if not json_files:
        print(f"[apply_choices] ⚠️ No JSON files found in {output_json_dir} to apply choices to.")
        return []

    results = []
    total = len(json_files)

    # Pre-extract rules list
    rules = choices.get("rules", []) if choices and isinstance(choices, dict) else []

    for idx, j in enumerate(json_files, start=1):
        try:
            with open(j, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue
        if not isinstance(data, dict) or "questions" not in data:
            continue

        # Build maps
        questions = data.get("questions", [])
        questions_map = {q.get("QID"): q for q in questions if isinstance(q, dict) and q.get("QID")}

        # Initialize counted=True for all questions unless already set
        for q in questions:
            q.setdefault("counted", True)

        choice_qids = set()
        total_choice_max_marks = 0

        # Process each rule
        for rule in rules:
            rtype = rule.get("type")
            if rtype == "or_groups":
                groups = rule.get("groups", [])
                scored = []  # (student_allotted_sum, group, group_rubric_sum)
                rule_max_possible = 0
                for group in groups:
                    qids = group.get("qids", [])
                    # Register choice QIDs
                    choice_qids.update(qids)
                    # Student allotted sum for this group
                    group_allotted = sum(
                        questions_map.get(qid, {}).get("allotted", 0)
                        for qid in qids
                    )
                    # Rubric max for this group
                    group_max = sum(
                        rubric_map.get(qid, {}).get("total_marks", 0)
                        for qid in qids
                    )
                    scored.append((group_allotted, group, group_max))
                    if group_max > rule_max_possible:
                        rule_max_possible = group_max

                # Add highest possible marks for this rule
                total_choice_max_marks += rule_max_possible

                # Find best group by student's allotted sum
                if scored:
                    best = max(scored, key=lambda x: x[0])[1]
                    # Mark non-winning groups as uncounted
                    for _, group, _ in scored:
                        if group is not best:
                            for qid in group.get("qids", []):
                                if qid in questions_map:
                                    questions_map[qid]["counted"] = False

            elif rtype == "pick_n":
                n = rule.get("n")
                pool = rule.get("from", [])
                if not isinstance(n, int) or n <= 0:
                    continue
                choice_qids.update(pool)

                # Sort pool by student's allotted (desc)
                scored_pool = sorted(
                    [(questions_map.get(qid, {}).get("allotted", 0), qid) for qid in pool],
                    key=lambda x: x[0],
                    reverse=True,
                )
                keep_qids = {qid for _, qid in scored_pool[:n]}
                # Mark others uncounted
                for _, qid in scored_pool[n:]:
                    if qid in questions_map:
                        questions_map[qid]["counted"] = False

                # For rule max possible, use rubric totals of top-n qids
                rubric_pool = sorted(
                    [rubric_map.get(qid, {}).get("total_marks", 0) for qid in pool],
                    reverse=True,
                )
                rule_max_possible = sum(rubric_pool[:n]) if rubric_pool else 0
                total_choice_max_marks += rule_max_possible

        # Compute mandatory max marks from rubric for QIDs not in any choice rule
        mandatory_max_marks = sum(
            data.get("total_marks", 0)
            for qid, data in rubric_map.items()
            if qid not in choice_qids
        )

        # Set total_score_max = mandatory + choice maxima
        data["total_score_max"] = mandatory_max_marks + total_choice_max_marks

        # Recompute student's allotted total (only counted questions)
        data["total_score_allotted"] = sum(
            q.get("allotted", 0) for q in questions if q.get("counted", True)
        )

        # Write back the JSON
        try:
            with open(j, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            print(f"[apply_choices] ✅ Updated {j} with choice logic")
        except Exception:
            pass

        results.append(data)
        if progress_callback:
            progress_callback(idx, total)

    # Rewrite master.csv
    csv_path = os.path.join(output_json_dir, "master.csv")
    try:
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["booklet", "score", "max_score"])
            for r in results:
                writer.writerow([r.get("Booklet_Number"), r.get("total_score_allotted"), r.get("total_score_max")])
        print(f"[apply_choices] ✅ master.csv updated at {csv_path}")
    except Exception:
        pass

    return results


def apply_choices_sync(output_json_dir: str, graded_dir: str | None = None, choices: dict | None = None, rubric: dict | None = None, progress_callback=None):
    """Synchronous wrapper for Celery tasks."""
    return apply_choices_to_json_dir(output_json_dir, graded_dir, choices, rubric, progress_callback)


# =============================================================================
# ZIP RESULTS — Create a zip archive of the parsed output folder
# =============================================================================

def create_results_zip(output_json_dir: str, output_zip_path: str | None = None) -> str:
    """
    Create a ZIP archive of the parsed output JSON folder.

    Args:
        output_json_dir: Path to the ``*_output_json`` directory containing
                         per-booklet JSONs + master.csv.
        output_zip_path: Desired path for the output ZIP. If None, uses
                         ``{output_json_dir}.zip``.

    Returns:
        Path to the created ZIP file.
    """
    import shutil

    output_json_dir = Path(output_json_dir)
    if not output_json_dir.is_dir():
        # Try parent in case the full output root was passed
        # e.g. outputs/exam_batch_1/ → look for exam_batch_1_output_json/
        parent = output_json_dir
        json_candidates = list(parent.glob("*_output_json"))
        if json_candidates:
            output_json_dir = json_candidates[0]
        else:
            # Check if the dir itself has JSON files
            if not list(output_json_dir.glob("*.json")) and not list(output_json_dir.glob("*.csv")):
                raise FileNotFoundError(
                    f"No parsed output directory found at or under: {output_json_dir}\n"
                    f"Expected a folder with per-booklet JSONs and master.csv."
                )

    if output_zip_path is None:
        output_zip_path = f"{output_json_dir}.zip"

    output_zip_path = Path(output_zip_path)

    print(f"[zip] Creating archive: {output_zip_path}")
    shutil.make_archive(
        base_name=str(output_zip_path.with_suffix("")),  # strip .zip — shutil adds it
        format="zip",
        root_dir=str(output_json_dir),
    )

    actual_path = output_zip_path
    if not actual_path.exists():
        # shutil.make_archive may create {base_name}.zip regardless of suffix
        actual_path = output_zip_path.with_suffix(".zip")

    print(f"[zip] Created: {actual_path} ({actual_path.stat().st_size / 1024:.1f} KB)")
    return str(actual_path)


# =============================================================================
# FULL PIPELINE ORCHESTRATOR
# =============================================================================

def run_pipeline(
    zip_path,
    output_base,
    key_file_override=None,
    sys_prompt="You are an OCR assistant. Transcribe the handwritten text exactly as written.",
    concurrency=360,
    qwen_port=QWEN_PORT,
    gemma_port=GEMMA_PORT,
    choices=None,
):
    """
    Run the full evaluation pipeline on a zip file of student answer PDFs.

    Steps: unzip → transcribe (Qwen) → rubric (Gemma) → evaluate (Gemma) → parse

    Args:
        zip_path: Path to the uploaded .zip file.
        output_base: Base directory for outputs (e.g. ./outputs).
        key_file_override: If set, use this as the answer key instead of auto-detecting.
        sys_prompt: System prompt for the transcription OCR step.
        concurrency: Max concurrent requests for transcription/grading.
        qwen_port: Port for Qwen VL transcription model (default 8080).
        gemma_port: Port for Gemma rubric + evaluation model (default 8000).
        choices: Choice rules for parse_graded_outputs (optional).
    """
    zip_path = Path(zip_path)
    zip_name = zip_path.stem  # e.g. "exam_batch_1" from "exam_batch_1.zip"
    output_root = Path(output_base) / zip_name

    # Set up sub-directories
    extract_dir = output_root / "_extracted"
    pics_dir = output_root / "pics"
    transcript_dir = output_root / "transcriptions"
    graded_dir = output_root / "graded"
    json_dir = output_root / f"{zip_name}_output_json"

    for d in [extract_dir, pics_dir, transcript_dir, graded_dir, json_dir]:
        d.mkdir(parents=True, exist_ok=True)

    # ── Step 1: Unzip ──────────────────────────────────────────────────────
    print("=" * 60)
    print("STEP 0/4: Extracting zip file...")
    print("=" * 60)
    extracted = unzip_pdfs(zip_path, extract_dir)
    pdf_dir = extracted["pdf_dir"]
    key_file = key_file_override or extracted["key_file"]

    # ── Step 2: Transcribe ─────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("STEP 1/4: Transcribing PDFs via Qwen...")
    print("=" * 60)
    _run_async(transcribe(
        pdf_dir=pdf_dir,
        pics_out_dir=str(pics_dir),
        transcript_out_dir=str(transcript_dir),
        sys_prompt=sys_prompt,
        concurrency=concurrency,
        port=qwen_port,
    ))

    # ── Step 3: Rubric ─────────────────────────────────────────────────────
    if key_file and os.path.isfile(key_file):
        print("\n" + "=" * 60)
        print("STEP 2/4: Generating rubric from answer key via Gemma...")
        print("=" * 60)
        _run_async(rubric(
            key_file_location=key_file,
            output_directory=str(graded_dir),
            port=gemma_port,
        ))
    else:
        print("\n⚠️  No answer key found. Skipping rubric generation.")
        print("   Provide a key PDF in the zip or pass key_file_override.")

    # ── Step 4: Evaluate ───────────────────────────────────────────────────
    if os.path.isdir(transcript_dir) and os.listdir(transcript_dir):
        print("\n" + "=" * 60)
        print("STEP 3/4: Evaluating (grading) transcriptions via Gemma...")
        print("=" * 60)
        # The grading prompt reads rubric.json from graded_dir automatically
        _run_async(evaluate(
            transcriptions_directory=str(transcript_dir),
            output_directory=str(graded_dir),
            concurrency=concurrency,
            port=gemma_port,
        ))
    else:
        print(f"\n⚠️  No transcripts found in {transcript_dir} — skipping evaluate step.")

    # ── Step 5: Parse ──────────────────────────────────────────────────────
    if os.path.isdir(graded_dir):
        print("\n" + "=" * 60)
        print("STEP 4/4: Parsing graded outputs into JSON...")
        print("=" * 60)
        parse_graded_outputs(
            graded_dir=str(graded_dir),
            output_dir=str(json_dir),
            choices=choices if choices and choices.get("rules") else None,
        )

    print(f"\n✅ Pipeline complete! All outputs in: {output_root}")
    return str(output_root)