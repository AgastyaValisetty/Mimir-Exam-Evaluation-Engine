import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { AppShell, PageHeader } from "@/components/app/AppShell";
import { useTheme } from "@/hooks/useTheme";
import { useAuth } from "@/hooks/useAuth";
import { formatDate } from "@/lib/format";
import { IconLogout, IconMoon, IconSun, IconDownload } from "@/components/app/Icons";
import { updateSettings, type UpdateSettingsRequest } from "@/api/auth";
import { useState, useEffect } from "react";

export const Route = createFileRoute("/profile")({
  head: () => ({ meta: [{ title: "Profile — KL AI Exam Evaluator" }] }),
  component: Profile,
});

function Profile() {
  const { theme, toggle } = useTheme();
  const { user, logout, refreshUser } = useAuth();
  const nav = useNavigate();
  const [downloadDir, setDownloadDir] = useState(user?.download_dir ?? "");
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  // Sync local state when user data loads
  useEffect(() => {
    if (user?.download_dir !== undefined) {
      setDownloadDir(user.download_dir);
    }
  }, [user?.download_dir]);

  const handleSignOut = () => {
    logout();
    nav({ to: "/login" });
  };

  const handleSaveDir = async () => {
    setSaving(true);
    setSaveMsg(null);
    try {
      await updateSettings({ download_dir: downloadDir });
      await refreshUser();
      setSaveMsg("Saved!");
      setTimeout(() => setSaveMsg(null), 2000);
    } catch {
      setSaveMsg("Failed to save");
      setTimeout(() => setSaveMsg(null), 2000);
    } finally {
      setSaving(false);
    }
  };

  if (!user) return null;

  return (
    <AppShell>
      <PageHeader title="Profile" subtitle="Your account details." />

      <div className="card mb-6">
        <div className="row mb-6">
          <span
            className="avatar"
            style={{ width: 56, height: 56, fontSize: "var(--text-lg)" }}
          >
            {user.username.slice(0, 2).toUpperCase()}
          </span>
          <div>
            <div style={{ fontSize: "var(--text-lg)", fontWeight: 600 }}>
              {user.username}
            </div>
            <div className="muted">
              {user.is_admin ? "Administrator" : "Faculty"}
            </div>
          </div>
        </div>

        <Row label="Username" value={user.username} />
        <Row label="Role" value={user.is_admin ? "Administrator" : "Faculty"} />
        <Row label="Member since" value={formatDate(user.created_at)} />
      </div>

      <div className="card mb-6">
        <div className="between">
          <div>
            <div style={{ fontWeight: 500 }}>Appearance</div>
            <div className="muted" style={{ fontSize: "var(--text-xs)" }}>
              Choose light or dark theme.
            </div>
          </div>
          <button className="btn btn-secondary" onClick={toggle}>
            {theme === "dark" ? <IconSun style={{ width: 16, height: 16 }} /> : <IconMoon style={{ width: 16, height: 16 }} />}
            {theme === "dark" ? "Switch to light" : "Switch to dark"}
          </button>
        </div>
      </div>

      <div className="card mb-6">
        <div style={{ fontWeight: 500, marginBottom: 4 }}>
          <IconDownload style={{ width: 16, height: 16, marginRight: 6, verticalAlign: "middle" }} />
          Download Directory
        </div>
        <div className="muted" style={{ fontSize: "var(--text-xs)", marginBottom: 12 }}>
          Server-side path where downloaded result ZIPs will also be saved.
        </div>
        <div className="row" style={{ gap: 8, alignItems: "flex-start" }}>
          <input
            type="text"
            className="input"
            placeholder="/path/to/download/folder"
            value={downloadDir}
            onChange={(e) => setDownloadDir(e.target.value)}
            style={{ flex: 1 }}
          />
          <button
            className="btn btn-primary"
            onClick={handleSaveDir}
            disabled={saving}
          >
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
        {saveMsg && (
          <div
            style={{
              marginTop: 8,
              fontSize: "var(--text-sm)",
              color: saveMsg === "Saved!" ? "var(--success)" : "var(--error)",
            }}
          >
            {saveMsg}
          </div>
        )}
      </div>

      <button className="btn btn-danger" onClick={handleSignOut}>
        <IconLogout style={{ width: 16, height: 16 }} /> Sign out
      </button>
    </AppShell>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div
      className="between"
      style={{ padding: "12px 0", borderTop: "1px solid var(--border)" }}
    >
      <span className="muted">{label}</span>
      <span>{value}</span>
    </div>
  );
}