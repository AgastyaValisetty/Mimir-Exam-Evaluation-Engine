// Shared type definitions used across the frontend.
// The real data comes from the API — this file only holds types.

export type JobStatus = "pending" | "queued" | "processing" | "completed" | "failed" | "retrying";
export type JobStep = "pending" | "unzipping" | "transcribing" | "processing_rubric" | "evaluating" | "parsing_evaluated_scripts" | "creating_zip" | "completed";