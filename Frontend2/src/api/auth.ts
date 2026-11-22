import { api } from "./client";

export interface LoginResponse {
  token: string;
  force_reset: boolean;
  is_admin: boolean;
}

export interface UserProfile {
  id: number;
  username: string;
  is_admin: boolean;
  force_reset: boolean;
  created_at: string;
  download_dir?: string;
}

export interface UpdateSettingsRequest {
  download_dir?: string;
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  const { data } = await api.post<LoginResponse>("/auth/login", { username, password });
  return data;
}

export async function resetPassword(newPassword: string): Promise<{ token: string; message: string }> {
  const { data } = await api.post<{ token: string; message: string }>("/auth/reset-password", {
    new_password: newPassword,
  });
  return data;
}

export async function refreshToken(): Promise<{ token: string }> {
  const { data } = await api.post<{ token: string }>("/auth/refresh");
  return data;
}

export async function getMe(): Promise<UserProfile> {
  const { data } = await api.get<UserProfile>("/auth/me");
  return data;
}

export async function updateSettings(settings: UpdateSettingsRequest): Promise<void> {
  await api.patch("/auth/me/settings", settings);
}