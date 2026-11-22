import { api } from "./client";

export interface User {
  id: number;
  username: string;
  is_admin: boolean;
  force_reset: boolean;
  created_at: string;
}

export async function getUsers(): Promise<User[]> {
  const { data } = await api.get<{ users: User[] }>("/auth/admin/users");
  return data.users;
}

export async function createUser(username: string, password: string): Promise<void> {
  await api.post("/auth/admin/create-user", { username, password });
}

export async function deleteUser(username: string): Promise<void> {
  await api.post("/auth/admin/delete-user", { username });
}