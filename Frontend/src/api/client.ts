import axios from "axios";

export const API_BASE = (import.meta.env.VITE_API_URL ?? "http://localhost:5000").trim().replace(/\/+$/, "");

/** WebSocket base URL derived from API_BASE (swap http→ws protocol). */
export const WS_BASE = API_BASE.replace(/^http/, "ws");

export const api = axios.create({
  baseURL: API_BASE,
  headers: { "Content-Type": "application/json" },
});

// Request interceptor: inject Bearer token from localStorage
api.interceptors.request.use((config) => {
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("mimir-token");
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

// Response interceptor: handle 401 globally — redirect to login
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (
      axios.isAxiosError(err) &&
      err.response?.status === 401 &&
      typeof window !== "undefined" &&
      !window.location.pathname.startsWith("/login")
    ) {
      localStorage.removeItem("mimir-token");
      window.location.href = "/login";
    }
    return Promise.reject(err);
  },
);