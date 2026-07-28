"""
Sequential pipeline: transcribe → rubric → evaluate → parse graded outputs.

Usage:
    python sequential.py

Edit the PATHS and CHOICES at the top of this file to match your exam setup.
"""

import asyncio
import os

# =============================================================================
# CONFIGURATION — Edit these to match your exam setup
# =============================================================================

# --- Paths ---
PDF_DIR = "./pdfs"                          # Folder containing student PDF answer sheets
PICS_OUT_DIR = "./pics"                     # Temp folder for converted images
TRANSCRIPT_OUT_DIR = "./transcripts"        # Output: transcription text files
GRADED_OUT_DIR = "./graded"                 # Output: graded text files
PARSED_OUT_DIR = "./parsed_json"            # Output: final JSON files

KEY_FILE = "./answer_key.pdf"               # The answer key / rubric PDF

SYSTEM_PROMPT_TRANSCRIBE = (
    "You are an OCR assistant. Transcribe the handwritten text exactly as written."
)

# --- Ports (default 8000 for all; change if your models run on different ports) ---
TRANSCRIBE_PORT = 8000
RUBRIC_PORT = 8000
EVALUATE_PORT = 8000

# --- Concurrency ---
CONCURRENCY = 360

# --- Choice rules (optional — set to None for no choice logic) ---
# Example: pick best 3 out of Q21-Q25
CHOICES = {
    "rules": [
        # {"type": "pick_n", "n": 3, "from": ["21", "22", "23", "24", "25"]},
        # {"type": "or_groups", "groups": [
        #     {"label": "A", "qids": ["3A", "3B"]},
        #     {"label": "B", "qids": ["4A", "4B"]}
        # ]}
    ]
}

# =============================================================================
# Pipeline
# =============================================================================

async def main():
    from exam_util import transcribe, rubric, evaluate, parse_graded_outputs

    # 1. TRANSCRIBE — convert PDFs → images → OCR text
    if not os.path.isdir(PDF_DIR):
        print(f"❌ PDF directory not found: {PDF_DIR}")
        return

    print("=" * 60)
    print("STEP 1/4: Transcribing PDFs...")
    print("=" * 60)
    await transcribe(
        pdf_dir=PDF_DIR,
        pics_out_dir=PICS_OUT_DIR,
        transcript_out_dir=TRANSCRIPT_OUT_DIR,
        sys_prompt=SYSTEM_PROMPT_TRANSCRIBE,
        concurrency=CONCURRENCY,
        port=TRANSCRIBE_PORT,
    )

    # 2. RUBRIC — extract grading key from answer key PDF
    if not os.path.isfile(KEY_FILE):
        print(f"⚠️  Key file not found: {KEY_FILE} — skipping rubric step.")
    else:
        print("\n" + "=" * 60)
        print("STEP 2/4: Generating rubric from answer key...")
        print("=" * 60)
        await rubric(
            key_file_location=KEY_FILE,
            output_directory=GRADED_OUT_DIR,
            port=RUBRIC_PORT,
        )

    # 3. EVALUATE — grade transcriptions against rubric
    if not os.path.isdir(TRANSCRIPT_OUT_DIR) or not os.listdir(TRANSCRIPT_OUT_DIR):
        print(f"⚠️  No transcripts found in {TRANSCRIPT_OUT_DIR} — skipping evaluate step.")
    else:
        print("\n" + "=" * 60)
        print("STEP 3/4: Evaluating (grading) transcripts...")
        print("=" * 60)
        await evaluate(
            transcriptions_directory=TRANSCRIPT_OUT_DIR,
            output_directory=GRADED_OUT_DIR,
            concurrency=CONCURRENCY,
            port=EVALUATE_PORT,
            # grading_prompt is optional — defaults to the built-in prompt
        )

    # 4. PARSE — convert graded text files to structured JSON
    if not os.path.isdir(GRADED_OUT_DIR):
        print(f"⚠️  Graded dir not found: {GRADED_OUT_DIR} — skipping parse step.")
    else:
        print("\n" + "=" * 60)
        print("STEP 4/4: Parsing graded outputs into JSON...")
        print("=" * 60)
        parse_graded_outputs(
            graded_dir=GRADED_OUT_DIR,
            output_dir=PARSED_OUT_DIR,
            choices=CHOICES if CHOICES["rules"] else None,
        )

    print("\n✅ Pipeline complete!")


if __name__ == "__main__":
    asyncio.run(main())
