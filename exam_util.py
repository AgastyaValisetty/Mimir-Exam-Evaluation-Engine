import os
import re
import time
import glob
import csv
import json
import base64
import asyncio
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed

import httpx
import aiofiles
import numpy as np
import fitz  # PyMuPDF
from pypdf import PdfReader
from openai import AsyncOpenAI
from tqdm.asyncio import tqdm

# =============================================================================
# SERVER AVAILABILITY CHECK
# =============================================================================

async def _check_server_async(port: int, host: str = "localhost", timeout: float = 3.0) -> bool:
    """Check if an LLM server (OpenAI-compatible /v1) is listening on host:port."""
    url = f"http://{host}:{port}/v1/models"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url)
            return resp.status_code < 500
    except (httpx.ConnectError, httpx.TimeoutException, httpx.RemoteProtocolError):
        return False


def _produce_dummy_transcriptions(pics_out_dir: str, transcript_out_dir: str):
    """Write placeholder transcription files for each student folder."""
    student_folders = sorted([
        f for f in os.listdir(pics_out_dir)
        if os.path.isdir(os.path.join(pics_out_dir, f))
    ])
    for folder in student_folders:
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
    print(f"  → {len(student_folders)} dummy transcription file(s) written.")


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


def _produce_dummy_evaluations(transcript_out_dir: str, output_directory: str):
    """Write a dummy graded file for each transcription so parsing can proceed."""
    scripts = sorted(glob.glob(os.path.join(transcript_out_dir, "*_transcription.txt")))
    if not scripts:
        print("  [dummy] No transcriptions found to grade.")
        return
    for filepath in scripts:
        booklet = os.path.basename(filepath).replace("_transcription.txt", "")
        out_path = os.path.join(output_directory, f"{booklet}_graded.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("TOTAL SCORE: 0/50\n\n")
            f.write("No evaluation performed — Gemma grading server was unreachable.\n")
        print(f"  [dummy] Wrote {out_path}")
    print(f"  → {len(scripts)} dummy graded file(s) written.")

# =============================================================================
# HELPER FUNCTIONS: PDF to Image (CPU Bound)
# =============================================================================

def _process_pdf(pdf_path_str, output_base_dir, zoom=1, ink_threshold=180, min_ink_pixels=1150):
    """Worker function to convert a single PDF into grayscale PNGs."""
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
                output_file = pdf_output_dir / f"{page_num}.png"
                pix.save(str(output_file))
                kept += 1
            else:
                skipped += 1

    return pdf_path.name, kept, skipped

def _convert_pdfs_to_images(pdf_dir, pics_out_dir):
    """Handles the multiprocessing pool for PDF conversion."""
    pdf_dir_path = Path(pdf_dir)
    Path(pics_out_dir).mkdir(parents=True, exist_ok=True)
    pdf_files = list(pdf_dir_path.glob("*.pdf"))
    
    max_workers = min(os.cpu_count(), 20)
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
# HELPER FUNCTIONS: Async OCR
# =============================================================================

async def _encode_image_async(image_path):
    async with aiofiles.open(image_path, "rb") as image_file:
        content = await image_file.read()
        return base64.b64encode(content).decode('utf-8')

def _natural_sort_key(s):
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', s)]

async def _transcribe_page(client, image_path, sys_prompt, semaphore, model="Qwen/Qwen3-VL-30B-A3B-Instruct"):
    async with semaphore: 
        base64_image = await _encode_image_async(image_path)
        messages = [
            {"role": "system", "content": sys_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}},
                    {"type": "text", "text": "Transcribe this page."}
                ]
            }
        ]
        response = await client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=2500,
            temperature=0.0
        )
        return response.choices[0].message.content

async def _process_page_wrapper(client, filename, img_path, sys_prompt, semaphore):
    try:
        raw_text = await _transcribe_page(client, img_path, sys_prompt, semaphore)
        clean_text = re.sub(r'\$\$\s*\\text\s*\{\s*(.*?)\s*\}\s*\$\$', r'\1', raw_text)
        clean_text = re.sub(r'\$\s*\\text\s*\{\s*(.*?)\s*\}\s*\$', r'\1', clean_text)
        clean_text = re.sub(r'(?<=\b[A-Za-z]) (?=[A-Za-z]\b)', '', clean_text)
        return filename, clean_text, None
    except Exception as e:
        return filename, None, str(e)

async def _process_student_folder(client, folder_name, base_dir, output_dir, sys_prompt, semaphore):
    folder_path = os.path.join(base_dir, folder_name)
    output_file = os.path.join(output_dir, f"{folder_name}_transcription.txt")
    
    valid_extensions = ('.png', '.jpg', '.jpeg', '.webp')
    image_files = [f for f in os.listdir(folder_path) if f.lower().endswith(valid_extensions)]
    image_files.sort(key=_natural_sort_key)
    
    if not image_files: return folder_name, 0
        
    async with aiofiles.open(output_file, "w", encoding="utf-8") as f:
        await f.write(f"=== TRANSCRIPTION FOR SCRIPT: {folder_name} ===\n\n")
        
    tasks = [_process_page_wrapper(client, fname, os.path.join(folder_path, fname), sys_prompt, semaphore) for fname in image_files]
    results = await asyncio.gather(*tasks)
    
    async with aiofiles.open(output_file, "a", encoding="utf-8") as f:
        for filename, clean_text, error in results:
            if error:
                await f.write(f"\n[ERROR processing {filename}: {error}]\n\n")
            else:
                await f.write(f"{'='*50}\n--- PAGE: {filename} ---\n{'='*50}\n\n{clean_text.strip()}\n\n\n")
                
    return folder_name, len(image_files)

# =============================================================================
# MAIN API FUNCTIONS
# =============================================================================

async def transcribe(pdf_dir, pics_out_dir, transcript_out_dir, sys_prompt, concurrency=360, port=8000):
    """
    1. Converts PDFs to images via multiprocessing.
    2. Runs async OCR using Qwen on Port {port}.

    If the LLM server is unreachable on the given port, waits 5 seconds
    and produces dummy transcription placeholders instead of crashing.
    """
    _convert_pdfs_to_images(pdf_dir, pics_out_dir)

    os.makedirs(transcript_out_dir, exist_ok=True)

    # ── Check if the LLM server is available ────────────────────────────────
    print(f"⏳ Checking Qwen server on localhost:{port}...")
    available = await _check_server_async(port)
    if not available:
        print(f"⚠️  Qwen server not found on localhost:{port}.")
        print("   Waiting 5 seconds and producing dummy transcriptions instead...")
        await asyncio.sleep(5)
        _produce_dummy_transcriptions(pics_out_dir, transcript_out_dir)
        print("✅ Dummy transcriptions written.")
        return

    custom_http_client = httpx.AsyncClient(limits=httpx.Limits(max_connections=500, max_keepalive_connections=500), timeout=httpx.Timeout(600.0))

    client = AsyncOpenAI(base_url=f"http://localhost:{port}/v1", api_key="token-is-ignored-by-vllm", http_client=custom_http_client)
    
    subfolders = [f for f in os.listdir(pics_out_dir) if os.path.isdir(os.path.join(pics_out_dir, f))]
    subfolders.sort(key=_natural_sort_key)
    
    print(f"🚀 Ignition! Firing up {len(subfolders)} concurrent student OCR scripts...")
    semaphore = asyncio.Semaphore(concurrency)
    
    tasks = [_process_student_folder(client, folder, pics_out_dir, transcript_out_dir, sys_prompt, semaphore) for folder in subfolders]
    results = await tqdm.gather(*tasks, desc="Folders Processed")
    
    total_pages = sum(count for _, count in results)
    print(f"\n✅ Transcriptions done! Processed {len(subfolders)} folders ({total_pages} total pages).")


async def rubric(key_file_location, output_directory, port=8000):
    """
    Extracts text from a PDF key and generates a structured JSON rubric using Gemma on Port {port}.

    If the LLM server is unreachable on the given port, waits 5 seconds
    and writes a stub rubric.json instead of crashing.
    """
    os.makedirs(output_directory, exist_ok=True)

    # ── Check if the LLM server is available ────────────────────────────────
    print(f"⏳ Checking Gemma server on localhost:{port}...")
    available = await _check_server_async(port)
    if not available:
        print(f"⚠️  Gemma server not found on localhost:{port}.")
        print("   Waiting 5 seconds and writing a stub rubric instead...")
        await asyncio.sleep(5)
        _produce_dummy_rubric(output_directory)
        return

    reader = PdfReader(key_file_location)
    pdf_content = "\n".join([page.extract_text() for page in reader.pages])
    
    client = AsyncOpenAI(base_url=f"http://localhost:{port}/v1", api_key="token-is-ignored-by-vllm")

    system_prompt_json = """You are an expert data extraction AI. Your ONLY job is to convert a raw exam answer key into a strict JSON rubric.

    You must extract the questions, marks, and grading criteria, and output them matching EXACTLY this schema:
    {
      "rubric_version": "1.0",
      "questions": {
        "1A": {
          "total_marks": 2,
          "question_type": "THEORY",
          "solution_type": "EXACT_ANSWER",
          "anchor_terms": ["term1", "term2"],
          "criteria": [
            {
              "description": "Correctly evaluates the expression",
              "marks": 2.0,
              "keywords": ["correct", "evaluate"],
              "expected_evidence": ["2", "output is 2"]
            }
          ]
        }
      }
    }
    
    RULES:
    1. Output ONLY valid JSON. No markdown formatting, no intro, no outro, no yapping.
    2. Dynamically determine the total_marks, keywords, and expected evidence based on the answer key text.
    3. Ensure every question from the key is included in the "questions" dictionary.
    """
    
    print("⏳ Generating rubric.json...")
    response = await client.chat.completions.create(
        model="google/gemma-4-31B-it",
        messages=[
            {"role": "system", "content": system_prompt_json},
            {"role": "user", "content": f"Convert this answer key to JSON:\n\n{pdf_content}"}
        ],
        temperature=0.0
    )
    
    json_text = re.search(r'\{.*\}', response.choices[0].message.content, re.DOTALL).group(0)
    with open(rubric_file, "w", encoding="utf-8") as f:
        f.write(json_text)
    print(f"🎉 Rubric saved to {rubric_file}")


async def _grade_script(client, filepath, output_dir, sys_prompt, semaphore):
    async with semaphore:
        booklet_number = os.path.basename(filepath).replace("_transcription.txt", "")
        with open(filepath, 'r', encoding='utf-8') as f:
            student_script = f.read()

        response = await client.chat.completions.create(
            model="google/gemma-4-31B-it",
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": f"Grade this script:\n\n{student_script}"}
            ],
            temperature=0.1
        )
        
        output = response.choices[0].message.content.strip()
        scores = re.findall(r'allotted:\s*([0-9.]+)', output, re.IGNORECASE)
        total = sum(float(s) for s in scores if s.replace('.', '', 1).isdigit())
        
        with open(os.path.join(output_dir, f"{booklet_number}_graded.txt"), 'w') as f:
            f.write(f"TOTAL SCORE: {total}/50\n\n{output}")
        return booklet_number, total

async def evaluate(transcriptions_directory, output_directory, grading_prompt=None, concurrency=360, port=8000):
    """
    Grades all transcriptions concurrently using Gemma on Port {port}.

    If the LLM server is unreachable on the given port, waits 5 seconds
    and produces dummy graded files instead of crashing.
    """
    os.makedirs(output_directory, exist_ok=True)

    scripts = glob.glob(os.path.join(transcriptions_directory, "*_transcription.txt"))
    if not scripts:
        print("⚠️ No scripts found in directory.")
        return

    # ── Check if the LLM server is available ────────────────────────────────
    print(f"⏳ Checking Gemma server on localhost:{port}...")
    available = await _check_server_async(port)
    if not available:
        print(f"⚠️  Gemma server not found on localhost:{port}.")
        print("   Waiting 5 seconds and producing dummy evaluations instead...")
        await asyncio.sleep(5)
        _produce_dummy_evaluations(transcriptions_directory, output_directory)
        print("✅ Dummy evaluations written.")
        return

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

    client = AsyncOpenAI(base_url=f"http://localhost:{port}/v1", api_key="token-is-ignored-by-vllm")
    
    print("🔥 Sending warm-up request to lock APC cache...")
    warmup_script = scripts[0]
    warmup_result = await _grade_script(client, warmup_script, output_directory, grading_prompt, asyncio.Semaphore(1))
    
    print(f"🧊 Cache locked! (Script {warmup_result[0]} graded). Unleashing the remaining {len(scripts)-1} scripts...")
    
    remaining_scripts = scripts[1:]
    semaphore = asyncio.Semaphore(concurrency)
    tasks = [_grade_script(client, s, output_directory, grading_prompt, semaphore) for s in remaining_scripts]
    
    results = await tqdm.gather(*tasks)
    all_results = [warmup_result] + results
    
    with open(os.path.join(output_directory, "master.csv"), 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["booklet", "score"])
        writer.writerows(all_results)
    
    print(f"✅ Evaluation complete! Check the '{output_directory}' folder.")


def _parse_graded_text(filepath):
    """
    Parse a single *_graded.txt file into structured data.
    Handles duplicate QIDs by keeping only the LAST occurrence (correction blocks).
    Returns (booklet_number, total_score_max, questions_list).
    """
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Extract booklet number from filename
    basename = os.path.basename(filepath)
    booklet_number = basename.replace("_graded.txt", "")

    # Parse TOTAL SCORE line
    total_match = re.search(r'TOTAL SCORE:\s*([0-9.]+)\s*/\s*([0-9.]+)', content)
    total_score_max = float(total_match.group(2)) if total_match else 0.0

    # Parse each QID block — blocks separated by blank lines
    questions = []
    blocks = re.split(r'\n\s*\n', content.strip())
    for block in blocks:
        qid_match = re.search(r'^QID:\s*(\S+)', block, re.MULTILINE)
        if not qid_match:
            continue
        max_match = re.search(r'max_marks:\s*([0-9.]+)', block)
        allotted_match = re.search(r'allotted:\s*([0-9.]+)', block)
        feedback_match = re.search(r'feedback:\s*(.+)', block, re.DOTALL)

        q = {
            "QID": qid_match.group(1),
            "max_marks": float(max_match.group(1)) if max_match else 0.0,
            "allotted": float(allotted_match.group(1)) if allotted_match else 0.0,
            "feedback": feedback_match.group(1).strip() if feedback_match else ""
        }
        questions.append(q)

    # Deduplicate: when a QID appears multiple times (e.g. correction block),
    # keep only the LAST occurrence
    seen = {}
    for q in questions:
        seen[q["QID"]] = q   # later entries overwrite earlier ones
    questions = list(seen.values())

    return booklet_number, total_score_max, questions


def _apply_choice_logic(questions, choices):
    """
    Apply choice rules to filter/modify the questions list.

    choices: a dict with a "rules" key containing a list of choice rules.

    Two rule types:
      {"type": "pick_n", "n": 3, "from": ["21","22","23","24","25"]}
        - Keep only the top N highest-scoring QIDs from the set.

      {"type": "or_groups", "groups": [{"label": "A", "qids": ["3A","3B"]}, ...]}
        - If student attempted questions from multiple groups, keep only
          the group with the highest total allotted, zero out the rest.

    Questions not covered by any rule are always kept as-is.
    """
    if not choices:
        return questions

    rules = choices if isinstance(choices, list) else choices.get("rules", [])

    # Build a set of all QIDs touched by any rule
    covered_qids = set()
    for rule in rules:
        if rule["type"] == "pick_n":
            covered_qids.update(rule["from"])
        elif rule["type"] == "or_groups":
            for group in rule["groups"]:
                covered_qids.update(group["qids"])

    # Build lookup from QID -> question dict
    q_by_id = {q["QID"]: q for q in questions}
    kept_qids = set(q["QID"] for q in questions)

    for rule in rules:
        if rule["type"] == "pick_n":
            n = rule["n"]
            pool = [qid for qid in rule["from"] if qid in q_by_id]
            # Sort by allotted descending
            pool.sort(key=lambda qid: q_by_id[qid]["allotted"], reverse=True)
            to_keep = set(pool[:n])
            to_zero = set(pool[n:])
            for qid in to_zero:
                q_by_id[qid]["allotted"] = 0.0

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
            winning_label = group_scores[0][0]
            winning_qids = set(group_scores[0][2])

            # Zero out QIDs from losing groups
            for g_label, _, g_qids in group_scores[1:]:
                for qid in g_qids:
                    if qid in q_by_id:
                        q_by_id[qid]["allotted"] = 0.0

    # Rebuild questions list, recalculate total
    result = []
    for q in questions:
        if q["QID"] in q_by_id:
            result.append(q_by_id[q["QID"]])

    return result


def parse_graded_outputs(graded_dir, output_dir=None, choices=None):
    """
    Parse all *_graded.txt files in graded_dir, apply choice logic, and write
    the resulting JSON files to output_dir (or return as a list of dicts).

    Args:
        graded_dir: Path to directory containing *_graded.txt files.
        output_dir: If provided, JSON files are written here.
        choices: A dict/list of choice rules. Example:
            {
              "rules": [
                {"type": "pick_n", "n": 3, "from": ["21","22","23","24","25"]},
                {"type": "or_groups", "groups": [
                    {"label": "A", "qids": ["3A","3B"]},
                    {"label": "B", "qids": ["4A","4B"]}
                ]}
              ]
            }
            If None, all questions are included as-is.

    Returns:
        List of dicts (one per booklet) if output_dir is None, otherwise None.
    """
    graded_files = sorted(glob.glob(os.path.join(graded_dir, "*_graded.txt")))
    if not graded_files:
        print("⚠️ No graded text files found.")
        return []

    results = []
    for filepath in graded_files:
        booklet_number, total_score_max, questions = _parse_graded_text(filepath)

        # Apply choice logic
        questions = _apply_choice_logic(questions, choices)

        # Recalculate total allotted
        total_allotted = sum(q["allotted"] for q in questions)

        # Recalculate total max based on kept questions (or keep original)
        total_max = sum(q["max_marks"] for q in questions)

        output = {
            "Booklet_Number": booklet_number,
            "total_score_allotted": total_allotted,
            "total_score_max": total_max,
            "questions": questions
        }

        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
            out_path = os.path.join(output_dir, f"{booklet_number}.json")
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(output, f, indent=4, ensure_ascii=False)
            print(f"✅ Wrote {out_path}")
        else:
            results.append(output)

    if not output_dir:
        return results