import { api } from "./client";

export interface Job {
  id: number;
  exam_id: string;
  filename: string;
  status: "pending" | "queued" | "processing" | "completed" | "failed" | "retrying";
  progress: number;
  step: "pending" | "transcribing" | "processing_rubric" | "evaluating" | "parsing_evaluated_scripts" | "completed";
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
  await api.post(`/jobs/${id}/retry`);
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
  // Use the API client's base URL + the download path
  const base = (import.meta.env.VITE_API_URL ?? "http://localhost:5000").trim().replace(/\/+$/, "");
  return `${base}/jobs/${id}/download`;
}

export async function deleteJob(id: number): Promise<void> {
  await api.delete(`/jobs/${id}`);
}