import { useEffect, useRef, useCallback } from "react";
import { WS_BASE } from "@/api/client";

export interface JobProgressEvent {
  job_id: number;
  status: string;
  step: string;
  progress: number;
  timestamp: string;
}

type MessageHandler = (data: JobProgressEvent) => void;

/**
 * Hook to connect to the job progress WebSocket.
 * Returns the latest event and a connected flag.
 */
export function useJobWebSocket(
  jobId: number | undefined,
  onMessage?: MessageHandler,
) {
  const wsRef = useRef<WebSocket | null>(null);
  const handlerRef = useRef(onMessage);
  handlerRef.current = onMessage;

  const connect = useCallback(() => {
    if (!jobId) return;

    const url = `${WS_BASE}/ws/${jobId}`;
    const ws = new WebSocket(url);

    ws.onopen = () => {
      console.log(`[WS] Connected to job #${jobId}`);
    };

    ws.onmessage = (event) => {
      try {
        const data: JobProgressEvent = JSON.parse(event.data);
        handlerRef.current?.(data);
      } catch {
        // ignore malformed messages
      }
    };

    ws.onclose = () => {
      console.log(`[WS] Disconnected from job #${jobId}`);
    };

    ws.onerror = () => {
      ws.close();
    };

    wsRef.current = ws;
  }, [jobId]);

  const disconnect = useCallback(() => {
    wsRef.current?.close();
    wsRef.current = null;
  }, []);

  useEffect(() => {
    connect();
    return () => disconnect();
  }, [connect, disconnect]);

  return { disconnect, reconnect: connect };
}