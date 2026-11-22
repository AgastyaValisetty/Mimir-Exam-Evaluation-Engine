import { Routes, Route, Navigate, useLocation } from "react-router-dom";
import { useEffect } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/hooks/useAuth";
import { JobNotificationBridge } from "@/hooks/useJobNotifications";
import { Toaster } from "sonner";

import Dashboard from "@/routes/index";
import JobsList from "@/routes/jobs.index";
import JobDetail from "@/routes/jobs.$id";
import Upload from "@/routes/upload";
import Admin from "@/routes/admin";
import Profile from "@/routes/profile";
import Login from "@/routes/login";
import ResetPassword from "@/routes/reset-password";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 0,
      retry: 1,
    },
  },
});

function AuthGate({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading, user } = useAuth();
  const location = useLocation();
  const publicPaths = ["/login", "/reset-password"];

  if (isLoading) {
    return (
      <div className="auth-shell">
        <div className="auth-card" style={{ textAlign: "center" }}>
          <p>Loading…</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated && !publicPaths.includes(location.pathname)) {
    const redirect = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?redirect=${redirect}`} replace />;
  }

  if (isAuthenticated && user?.force_reset && location.pathname !== "/reset-password") {
    return <Navigate to="/reset-password" replace />;
  }

  return <>{children}</>;
}

export default function App() {
  useEffect(() => {
    const stored = localStorage.getItem("kl-ai-theme");
    const prefers = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const theme = stored ?? (prefers ? "dark" : "light");
    document.documentElement.setAttribute("data-theme", theme);
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <JobNotificationBridge />
        <Toaster position="top-right" richColors />
        <AuthGate>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/jobs" element={<JobsList />} />
            <Route path="/jobs/:id" element={<JobDetail />} />
            <Route path="/upload" element={<Upload />} />
            <Route path="/admin" element={<Admin />} />
            <Route path="/profile" element={<Profile />} />
            <Route path="/login" element={<Login />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AuthGate>
      </AuthProvider>
    </QueryClientProvider>
  );
}
