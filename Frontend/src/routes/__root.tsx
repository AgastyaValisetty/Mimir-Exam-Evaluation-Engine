import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  Outlet,
  createRootRouteWithContext,
  useRouter,
  HeadContent,
  Scripts,
  Link,
  useLocation,
} from "@tanstack/react-router";
import { useEffect, type ReactNode } from "react";

import appCss from "../styles.css?url";
import { reportLovableError } from "../lib/lovable-error-reporting";
import { AuthProvider, useAuth } from "@/hooks/useAuth";

function NotFoundComponent() {
  return (
    <div className="auth-shell">
      <div className="auth-card" style={{ textAlign: "center" }}>
        <div className="auth-brand">404</div>
        <p className="auth-tagline">This page doesn't exist.</p>
        <Link to="/" className="btn btn-primary btn-block">
          Go home
        </Link>
      </div>
    </div>
  );
}

function ErrorComponent({ error, reset }: { error: Error; reset: () => void }) {
  const router = useRouter();
  useEffect(() => {
    reportLovableError(error, { boundary: "tanstack_root_error_component" });
  }, [error]);
  return (
    <div className="auth-shell">
      <div className="auth-card" style={{ textAlign: "center" }}>
        <div className="auth-brand">Something broke</div>
        <p className="auth-tagline">We hit an unexpected error loading this page.</p>
        <div className="row" style={{ justifyContent: "center" }}>
          <button
            className="btn btn-primary"
            onClick={() => {
              router.invalidate();
              reset();
            }}
          >
            Try again
          </button>
          <a href="/" className="btn btn-secondary">
            Go home
          </a>
        </div>
      </div>
    </div>
  );
}

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  head: () => ({
    meta: [
      { charSet: "utf-8" },
      { name: "viewport", content: "width=device-width, initial-scale=1" },
      { title: "Mimir — Wisdom in evaluation" },
      {
        name: "description",
        content:
          "Mimir evaluates university exams with the omniscience of the god of wisdom. An internal faculty tool for uploading, processing, and reviewing exam jobs.",
      },
      { name: "author", content: "Mimir" },
      { property: "og:title", content: "Mimir — Wisdom in evaluation" },
      {
        property: "og:description",
        content: "Internal evaluation platform for university faculty.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
    links: [
      { rel: "stylesheet", href: appCss },
      { rel: "icon", href: "/favicon.ico", type: "image/x-icon" },
      { rel: "preconnect", href: "https://fonts.googleapis.com" },
      { rel: "preconnect", href: "https://fonts.gstatic.com", crossOrigin: "anonymous" },
      {
        rel: "stylesheet",
        href: "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400&display=swap",
      },
    ],
  }),
  shellComponent: RootShell,
  component: RootComponent,
  notFoundComponent: NotFoundComponent,
  errorComponent: ErrorComponent,
});

function RootShell({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <HeadContent />
      </head>
      <body>
        {children}
        <Scripts />
      </body>
    </html>
  );
}

function RootComponent() {
  const { queryClient } = Route.useRouteContext();
  useEffect(() => {
    if (typeof window === "undefined") return;
    const stored = localStorage.getItem("mimir-theme");
    const prefers = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const theme = stored ?? (prefers ? "dark" : "light");
    document.documentElement.setAttribute("data-theme", theme);
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <AuthGate />
      </AuthProvider>
    </QueryClientProvider>
  );
}

function AuthGate() {
  const { isAuthenticated, isLoading, user } = useAuth();
  const location = useLocation();
  const publicPaths = ["/login", "/reset-password"];

  // Show loading while checking auth
  if (isLoading) {
    return (
      <div className="auth-shell">
        <div className="auth-card" style={{ textAlign: "center" }}>
          <p>Loading…</p>
        </div>
      </div>
    );
  }

  // Not authenticated and not on a public page → redirect to login
  if (!isAuthenticated && !publicPaths.includes(location.pathname)) {
    const redirect = encodeURIComponent(location.pathname);
    window.location.href = `/login?redirect=${redirect}`;
    return null;
  }

  // Force password reset — redirect to reset page
  if (isAuthenticated && user?.force_reset && location.pathname !== "/reset-password") {
    window.location.href = "/reset-password";
    return null;
  }

  return <Outlet />;
}
