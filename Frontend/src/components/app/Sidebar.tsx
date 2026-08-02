import { Link, useRouterState, useNavigate } from "@tanstack/react-router";
import { useTheme } from "@/hooks/useTheme";
import { useAuth } from "@/hooks/useAuth";
import {
  IconDashboard,
  IconUpload,
  IconJobs,
  IconShield,
  IconUser,
  IconSun,
  IconMoon,
  IconLogout,
} from "./Icons";

const items = [
  { to: "/", label: "Dashboard", icon: IconDashboard },
  { to: "/upload", label: "Upload", icon: IconUpload },
  { to: "/jobs", label: "Jobs", icon: IconJobs },
  { to: "/admin", label: "Admin", icon: IconShield, adminOnly: true },
];

export function Sidebar() {
  const { theme, toggle } = useTheme();
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const pathname = useRouterState({ select: (s) => s.location.pathname });

  const isActive = (to: string) =>
    to === "/" ? pathname === "/" : pathname === to || pathname.startsWith(to + "/");

  const handleSignOut = () => {
    logout();
    nav({ to: "/login" });
  };

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <img src="/KL_Logo.png" alt="College Logo" className="sidebar-brand-logo" />
        <span>KL AI Exam Evaluator</span>
      </div>

      <nav className="sidebar-nav">
        {items.map((item) => {
          if (item.adminOnly && !user?.is_admin) return null;
          const Icon = item.icon;
          const active = isActive(item.to);
          return (
            <Link
              key={item.to}
              to={item.to}
              className={`nav-item${active ? " active" : ""}`}
            >
              <Icon />
              <span>{item.label}</span>
            </Link>
          );
        })}

        <div className="sidebar-section">Account</div>
        <Link
          to="/profile"
          className={`nav-item${isActive("/profile") ? " active" : ""}`}
        >
          <IconUser />
          <span>Profile</span>
        </Link>
      </nav>

      <div className="sidebar-footer">
        <button className="nav-item" onClick={toggle} aria-label="Toggle theme">
          {theme === "dark" ? <IconSun /> : <IconMoon />}
          <span>{theme === "dark" ? "Light mode" : "Dark mode"}</span>
        </button>
        <div className="sidebar-user">
          <span className="avatar">{user?.username?.slice(0, 2).toUpperCase() ?? "?"}</span>
          <div className="sidebar-user-info">
            <span className="sidebar-user-name">{user?.username ?? "User"}</span>
            <span className="sidebar-user-role">
              {user?.is_admin ? "Administrator" : "Faculty"}
            </span>
          </div>
        </div>
        <button className="nav-item" onClick={handleSignOut} style={{ width: "100%", textAlign: "left" }}>
          <IconLogout />
          <span>Sign out</span>
        </button>
        <div className="sidebar-credit">
          Built by <a href="mailto:valisettyagastya00@gmail.com" target="_blank" rel="noopener noreferrer">Agastya Valisetty</a>
        </div>
      </div>
    </aside>
  );
}