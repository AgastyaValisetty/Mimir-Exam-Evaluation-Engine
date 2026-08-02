import { createFileRoute, useNavigate, useSearch } from "@tanstack/react-router";
import { useState } from "react";
import { useTheme } from "@/hooks/useTheme";
import { useAuth } from "@/hooks/useAuth";
import { IconMoon, IconSun } from "@/components/app/Icons";

export const Route = createFileRoute("/login")({
  head: () => ({ meta: [{ title: "Sign in — KL AI Exam Evaluator" }] }),
  component: Login,
});

function Login() {
  const nav = useNavigate();
  const search = useSearch({ from: Route.id });
  const redirect = (search as { redirect?: string }).redirect ?? "/";
  const { theme, toggle } = useTheme();
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!username || !password) {
      setError("Enter your username and password.");
      return;
    }
    setLoading(true);
    try {
      await login(username, password);
      nav({ to: redirect });
    } catch (err: unknown) {
      if (err instanceof Error && err.message === "FORCE_RESET") {
        nav({ to: "/reset-password" });
        return;
      }
      setError(
        err instanceof Error && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
            "Invalid credentials. Try again."
          : "Login failed. Try again.",
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-shell">
      <img src="/KL_Logo.png" alt="College Logo" className="auth-page-corner-logo" />
      <div className="auth-corner-toggle">
        <button className="btn btn-ghost btn-icon" onClick={toggle} aria-label="Toggle theme">
          {theme === "dark" ? <IconSun /> : <IconMoon />}
        </button>
      </div>
      <form className="auth-card" onSubmit={onSubmit}>
        <div className="auth-brand">KL AI Exam Evaluator</div>
        <p className="auth-tagline">Powering smarter evaluation.</p>

        <div className="field">
          <label className="label" htmlFor="username">Username</label>
          <input
            id="username"
            className="input"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            autoFocus
          />
        </div>
        <div className="field">
          <label className="label" htmlFor="password">Password</label>
          <input
            id="password"
            className="input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
          />
        </div>

        {error && <p className="field-error mb-4">{error}</p>}

        <button className="btn btn-primary btn-block" disabled={loading} type="submit">
          {loading ? "Signing in…" : "Sign in"}
        </button>

        <div className="auth-credit">
          Built by <a href="mailto:valisettyagastya00@gmail.com" target="_blank" rel="noopener noreferrer">Agastya Valisetty</a>
        </div>
      </form>
    </div>
  );
}