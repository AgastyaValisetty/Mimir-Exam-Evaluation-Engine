// Single source of truth for the API and WebSocket base URLs.
// Both derive from Vite env vars with fallback. If VITE_WS_URL is omitted,
// it is automatically derived from VITE_API_URL (http -> ws, https -> wss).

const normalize = (url: string) => url.trim().replace(/\/+$/, "");

const rawApiUrl = (import.meta.env.VITE_API_URL ?? "http://localhost:3000").trim();
export const API_BASE = normalize(rawApiUrl);

export const WS_BASE = normalize(
  import.meta.env.VITE_WS_URL
    ? import.meta.env.VITE_WS_URL
    : rawApiUrl.replace(/^http:\/\//i, "ws://").replace(/^https:\/\//i, "wss://")
);
