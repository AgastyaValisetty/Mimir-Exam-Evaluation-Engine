import { api } from "./client";
import { API_BASE } from "@/lib/urls";

export type JobStatus = "pending" | "queued" | "processing" | "completed" | "failed" | "retrying";
export type JobStep =
  | "pending"
  | "unzipping"
  | "transcribing"
  | "processing_rubric"
  | "evaluating"
  | "parsing_evaluated_scripts"
  | "creating_zip"
  | "completed";

export interface Job {
  id: number;
  exam_id: string;
  filename: string;
  status: JobStatus;
  progress: number;
  step: JobStep;
  created_by: string;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  error_msg?: string | null;
}

export interface JobListResponse {
  jobs: Job[];
  total: number;
}

export async function getJobs(params?: {
  status?: string;
  q?: string;
  limit?: number;
  offset?: number;
}): Promise<JobListResponse> {
  const query: Record<string, string> = {};
  if (params?.status) query.status = params.status;
  if (params?.q) query.q = params.q;
  if (params?.limit) query.limit = String(params.limit);
  if (params?.offset) query.offset = String(params.offset);
  const { data } = await api.get<JobListResponse>("/jobs", { params: query });
  return data;
}

export async function getJob(id: number): Promise<Job> {
  const { data } = await api.get<{ job: Job }>(`/jobs/${id}`);
  return data.job;
}

export async function retryJob(id: number): Promise<void> {
  await api.post(`/jobs/${id}/retry`, {});
}

export interface JobResultsResponse {
  message: string;
  job_id: number;
  filename: string;
  results_available: boolean;
  download_url: string;
}

export async function getJobResults(id: number): Promise<JobResultsResponse> {
  const { data } = await api.get<JobResultsResponse>(`/jobs/${id}/results`);
  return data;
}

export function getJobDownloadUrl(id: number): string {
  return `${API_BASE}/jobs/${id}/download`;
}

export interface StudentResult {
  booklet: string;
  score: number;
  max_score: number;
}

export interface JobCsvResponse {
  job_id: number;
  filename: string;
  count: number;
  students: StudentResult[];
  download_url: string;
}

export async function getJobResultsCsv(id: number): Promise<JobCsvResponse> {
  const { data } = await api.get<JobCsvResponse>(`/jobs/${id}/results/csv`);
  return data;
}

export interface StudentQuestion {
  QID: string;
  max_marks: number;
  allotted: number;
  feedback: string;
  counted: boolean;
}

export interface StudentDetail {
  Booklet_Number: string;
  total_score_allotted: number;
  total_score_max: number;
  questions: StudentQuestion[];
  answer_script?: string | null;
}

export async function getStudentDetail(id: number, booklet: string): Promise<StudentDetail> {
  const { data } = await api.get<StudentDetail>(
    `/jobs/${id}/students/${encodeURIComponent(booklet)}`,
  );
  return data;
}

export function getStudentPdfUrl(id: number, booklet: string): string {
  return `${API_BASE}/jobs/${id}/students/${encodeURIComponent(booklet)}/pdf`;
}

export function getJobCsvDownloadUrl(id: number): string {
  return `${API_BASE}/jobs/${id}/results/csv/download`;
}

export interface RubricCriterion {
  description?: string;
  marks?: number;
  keywords?: string[];
  expected_evidence?: string[];
}

export interface RubricQuestion {
  total_marks?: number;
  question_type?: string;
  solution_type?: string;
  anchor_terms?: string[];
  criteria?: RubricCriterion[] | Record<string, RubricCriterion>;
}

export interface Rubric {
  rubric_version?: string;
  note?: string;
  questions?: Record<string, RubricQuestion> | RubricQuestion[];
}

export async function getRubric(id: number): Promise<Rubric> {
  const { data } = await api.get<Rubric>(`/jobs/${id}/rubric`);
  return data;
}

export async function deleteJob(id: number): Promise<void> {
  await api.delete(`/jobs/${id}`);
}