import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useAuth } from "@/hooks/useAuth";

export const Route = createFileRoute("/reset-password")({
  head: () => ({ meta: [{ title: "Set your password — KL AI Exam Evaluator" }] }),
  component: ResetPassword,
});

function ResetPassword() {
  const nav = useNavigate();
  const { resetPassword } = useAuth();
  const [p1, setP1] = useState("");
  const [p2, setP2] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (p1.length < 6) return setErr("Password must be at least 6 characters.");
    if (p1 !== p2) return setErr("Passwords don't match.");
    setErr(null);
    setLoading(true);

    try {
      await resetPassword(p1);
      nav({ to: "/" });
    } catch (err: unknown) {
      setErr(
        err instanceof Error && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
            "Failed to reset password."
          : "Failed to reset password.",
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-shell">
      <form className="auth-card" onSubmit={onSubmit}>
        <div className="auth-brand">Set your password</div>
        <p className="auth-tagline">
          Your admin-assigned password needs to be changed before you can continue.
        </p>
        <div className="field">
          <label className="label">New password</label>
          <input
            className="input"
            type="password"
            value={p1}
            onChange={(e) => setP1(e.target.value)}
          />
        </div>
        <div className="field">
          <label className="label">Confirm password</label>
          <input
            className="input"
            type="password"
            value={p2}
            onChange={(e) => setP2(e.target.value)}
          />
        </div>
        {err && <p className="field-error mb-4">{err}</p>}
        <button className="btn btn-primary btn-block" disabled={loading} type="submit">
          {loading ? "Saving…" : "Reset password"}
        </button>
      </form>
    </div>
  );
}