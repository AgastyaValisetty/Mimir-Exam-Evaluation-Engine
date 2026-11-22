import { useEffect } from "react";
import { toast } from "sonner";
import { useNavigate } from "react-router-dom";
import { WS_BASE } from "@/lib/urls";

export interface JobNotification {
  type: "job_notification";
  job_id: number;
  filename: string | null;
  status: "completed" | "failed";
  timestamp: string;
}

/**
 * Mount once in the app shell. Listens on the global job-notifications
 * WebSocket and pops a Sonner toast whenever a job finishes (or fails),
 * with a "View" action that jumps to the job detail page.
 */
export function JobNotificationBridge() {
  const nav = useNavigate();

  useEffect(() => {
    let ws: WebSocket | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let closedByUs = false;

    const open = () => {
      ws = new WebSocket(`${WS_BASE}/ws/notifications`);

      ws.onopen = () => {
        console.log("[WS] Connected to job notifications");
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data) as JobNotification;
          if (data.type !== "job_notification") return;

          const viewAction = {
            label: "View",
            onClick: () => nav(`/jobs/${data.job_id}`),
          };

          if (data.status === "completed") {
            toast.success(`Job #${data.job_id} finished`, {
              description: data.filename ?? "Evaluation complete",
              action: viewAction,
            });
          } else if (data.status === "failed") {
            toast.error(`Job #${data.job_id} failed`, {
              description: data.filename ?? "Something went wrong",
              action: viewAction,
            });
          }
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        if (closedByUs) return;
        // Unexpected close — reconnect after a short delay.
        retryTimer = setTimeout(open, 3000);
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    open();

    return () => {
      closedByUs = true;
      if (retryTimer) clearTimeout(retryTimer);
      ws?.close();
    };
  }, [nav]);

  return null;
}
