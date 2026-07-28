import { api } from "./client";
import type { ChoiceInfo } from "@/components/mimir/ChoiceRulesEditor";

export interface UploadChunkResult {
  status: string;
  chunk: number;
  total: number;
  filename: string;
  job_id?: number;
}

export async function uploadChunk(
  file: Blob,
  filename: string,
  examId: string,
  chunkIndex: number,
  totalChunks: number,
  choiceInfo: ChoiceInfo,
): Promise<UploadChunkResult> {
  const formData = new FormData();
  formData.append("file", file, filename);
  formData.append("filename", filename);
  formData.append("exam_id", examId);
  formData.append("chunk_index", String(chunkIndex));
  formData.append("total_chunks", String(totalChunks));
  if (chunkIndex + 1 === totalChunks) {
    formData.append("choice_info", JSON.stringify(choiceInfo));
  }

  const { data } = await api.post<UploadChunkResult>("/upload-chunk/", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}
