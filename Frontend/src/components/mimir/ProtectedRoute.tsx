import { useLocation } from "@tanstack/react-router";
import { useAuth } from "@/hooks/useAuth";

export function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading, user } = useAuth();
  const location = useLocation();

  // Show nothing while checking auth on initial load
  if (isLoading) {
    return <div className="auth-shell"><div className="auth-card" style={{ textAlign: "center" }}><p>Loading…</p></div></div>;
  }

  // Not authenticated → redirect to login
  if (!isAuthenticated) {
    const redirect = encodeURIComponent(location.pathname);
    window.location.href = `/login?redirect=${redirect}`;
    return null;
  }

  // Force password reset — redirect to reset page (but avoid loops)
  if (user?.force_reset && location.pathname !== "/reset-password") {
    window.location.href = "/reset-password";
    return null;
  }

  return <>{children}</>;
}