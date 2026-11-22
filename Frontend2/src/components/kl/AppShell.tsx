import type { ReactNode } from "react";
import { Sidebar } from "./Sidebar";
import { Toaster } from "@/components/ui/sonner";
import { JobNotificationBridge } from "@/hooks/useJobNotifications";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="app-shell">
      <Sidebar />
      <main className="main">
        <div className="main-inner">
          {children}
          <footer style={{
            marginTop: "48px",
            paddingTop: "16px",
            borderTop: "1px solid var(--border)",
            fontSize: "12px",
            color: "var(--text-tertiary)",
            display: "flex",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: "12px",
          }}>
            <div>
              <span style={{ fontWeight: 600, color: "var(--text-secondary)" }}>Valisetty Robotics</span>
              <span style={{ margin: "0 6px" }}>·</span>
              <span>Agastya Valisetty</span>
            </div>
            <div style={{ display: "flex", gap: "16px", flexWrap: "wrap" }}>
              <span>Ph: +91 7075943035</span>
              <span>Email: <a href="mailto:valisettyagastya00@gmail.com" style={{ color: "inherit", textDecoration: "underline" }}>valisettyagastya00@gmail.com</a></span>
            </div>
          </footer>
        </div>
      </main>
      {/* Global job-completion toasts (bottom-right) */}
      <JobNotificationBridge />
      <Toaster position="bottom-right" richColors />
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="row">{actions}</div>}
    </div>
  );
}
