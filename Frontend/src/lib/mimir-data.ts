// Mock data + tiny stores. Swap for axios calls to /api/v1 later.
export type JobStatus = "pending" | "queued" | "processing" | "completed" | "failed" | "retrying";
export type JobStep = "pending" | "unzipping" | "transcribing" | "processing_rubric" | "evaluating" | "parsing_evaluated_scripts" | "creating_zip" | "completed";

export interface Job {
  id: number;
  exam_id: string;
  filename: string;
  status: JobStatus;
  created_at: string;
  started_at?: string;
  completed_at?: string;
  progress?: number;
}

export interface User {
  id: number;
  username: string;
  is_admin: boolean;
  force_reset: boolean;
  created_at: string;
}

const now = Date.now();
const daysAgo = (d: number) => new Date(now - d * 86400000).toISOString();

export const mockJobs: Job[] = [
  { id: 1042, exam_id: "CS101-MID", filename: "midterm_batch_a.pdf", status: "completed", created_at: daysAgo(0), started_at: daysAgo(0), completed_at: daysAgo(0), progress: 100 },
  { id: 1041, exam_id: "CS101-MID", filename: "midterm_batch_b.pdf", status: "processing", created_at: daysAgo(0), started_at: daysAgo(0), progress: 62 },
  { id: 1040, exam_id: "MATH204-FIN", filename: "final_scans_01.pdf", status: "failed", created_at: daysAgo(1), started_at: daysAgo(1), completed_at: daysAgo(1), progress: 34 },
  { id: 1039, exam_id: "MATH204-FIN", filename: "final_scans_02.pdf", status: "completed", created_at: daysAgo(1), started_at: daysAgo(1), completed_at: daysAgo(1), progress: 100 },
  { id: 1038, exam_id: "PHYS110-QZ3", filename: "quiz3_all.pdf", status: "retrying", created_at: daysAgo(2), started_at: daysAgo(2), progress: 12 },
  { id: 1037, exam_id: "PHYS110-QZ2", filename: "quiz2_all.pdf", status: "completed", created_at: daysAgo(3), completed_at: daysAgo(3), progress: 100 },
  { id: 1036, exam_id: "ENG201-ESSAY", filename: "essays_group_a.pdf", status: "completed", created_at: daysAgo(4), completed_at: daysAgo(4), progress: 100 },
  { id: 1035, exam_id: "ENG201-ESSAY", filename: "essays_group_b.pdf", status: "pending", created_at: daysAgo(5), progress: 0 },
];

export const mockUsers: User[] = [
  { id: 1, username: "admin", is_admin: true, force_reset: false, created_at: daysAgo(120) },
  { id: 2, username: "j.smith", is_admin: false, force_reset: false, created_at: daysAgo(60) },
  { id: 3, username: "a.patel", is_admin: false, force_reset: true, created_at: daysAgo(2) },
  { id: 4, username: "m.chen", is_admin: false, force_reset: false, created_at: daysAgo(30) },
];

export const currentUser = {
  username: "j.smith",
  is_admin: true,
  created_at: daysAgo(60),
};

export const sampleLogs = `[10:04:12] INFO  Job 1041 initialized
[10:04:12] INFO  Received 12 chunks, total 24.6 MB
[10:04:13] INFO  Starting OCR pipeline (tesseract v5.3.1)
[10:04:14] INFO  Chunk 1/12 processed (2.1s)
[10:04:16] INFO  Chunk 2/12 processed (1.8s)
[10:04:18] INFO  Chunk 3/12 processed (2.0s)
[10:04:20] INFO  Chunk 4/12 processed (1.9s)
[10:04:22] WARN  Chunk 5/12 low confidence on page 3 — retrying
[10:04:25] INFO  Chunk 5/12 processed (3.1s)
[10:04:27] INFO  Chunk 6/12 processed (1.7s)
[10:04:29] INFO  Chunk 7/12 processed (2.2s)
[10:04:31] INFO  Evaluating responses against answer key`;
