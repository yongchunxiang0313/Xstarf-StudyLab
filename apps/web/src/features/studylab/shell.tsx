import { useState, type ReactNode } from "react";
import { Link, useRouterState } from "@tanstack/react-router";
import {
  LayoutDashboard,
  BookOpen,
  Files,
  Layers,
  Brain,
  ClipboardCheck,
  ChartNoAxesCombined,
  Settings,
  UserRound,
  PanelLeftClose,
  PanelLeftOpen,
  Menu,
  X,
  ArrowUpRight,
  ShieldCheck,
  GraduationCap,
  ChevronRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { PUBLIC_PATHS } from "./public-paths";
import { useLab } from "./store";
const items = [
  { name: "Overview", path: "/", icon: LayoutDashboard },
  { name: "My Courses", path: "/courses", icon: BookOpen },
  { name: "Course Materials", path: "/materials", icon: Files },
  { name: "Flashcards", path: "/flashcards", icon: Layers },
  { name: "Study Mode", path: "/study", icon: Brain },
  { name: "Quiz Mode", path: "/quiz", icon: ClipboardCheck },
  { name: "Analytics", path: "/analytics", icon: ChartNoAxesCombined },
  { name: "Account", path: "/account", icon: UserRound },
  { name: "Settings", path: "/settings", icon: Settings },
] as const;
export function LabShell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const path = useRouterState({ select: (state) => state.location.pathname });
  const current = items.find((i) => i.path === path)?.name ?? "Workspace";
  const { data, saved, ready, user } = useLab();
  if (PUBLIC_PATHS.includes(path)) return <>{children}</>;
  const initials = (user.displayName || user.email).slice(0, 2).toUpperCase() || "XS";
  return (
    <div className={`app-shell ${collapsed ? "sidebar-collapsed" : ""}`}>
      {mobile && <div className="mobile-scrim" onClick={() => setMobile(false)} />}
      <aside className={`app-sidebar ${mobile ? "sidebar-mobile-open" : ""}`}>
        <Link to="/" className="brand" onClick={() => setMobile(false)}>
          <span className="brand-symbol">
            <GraduationCap size={25} />
          </span>
          <span className="brand-type">
            Xstarf
            <span>
              StudyLab<span className="brand-dot">.</span>
            </span>
          </span>
        </Link>
        <Button
          variant="nav"
          size="icon"
          className="mobile-sidebar-close"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        >
          <X />
        </Button>
        <div className="sidebar-label">WORKSPACE</div>
        <nav className="sidebar-nav">
          {items.map((item) => (
            <div key={item.path} className={item.path === "/account" ? "settings-nav" : ""}>
              <Button
                variant={path === item.path ? "navActive" : "nav"}
                asChild
                title={collapsed ? item.name : undefined}
              >
                <Link to={item.path} onClick={() => setMobile(false)}>
                  <item.icon size={19} />
                  <span>{item.name}</span>
                  {item.path === "/flashcards" && data.cards.length > 0 && (
                    <small>{data.cards.length}</small>
                  )}
                </Link>
              </Button>
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="local-note">
            <span className="local-note-icon">
              <ShieldCheck size={20} />
            </span>
            <h3>Your workspace. Your data.</h3>
            <p>
              Stored in your StudyLab account.
              <br />
              Export a copy anytime.
            </p>
            <Link to="/settings">
              Manage your data <ArrowUpRight size={14} />
            </Link>
          </div>
          <Button
            variant="nav"
            className="collapse-button"
            onClick={() => setCollapsed((v) => !v)}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
            <span>Collapse sidebar</span>
          </Button>
          <div className="sidebar-footer">
            <Link to="/account" className="avatar" title="Account">
              {initials}
            </Link>
            <div>
              <strong>{user.displayName || "Personal workspace"}</strong>
              <small>{user.email}</small>
            </div>
            <span className="status-dot" />
          </div>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="breadcrumb">
            <Button
              variant="ghost"
              size="icon"
              className="mobile-menu"
              aria-label="Open navigation"
              onClick={() => setMobile(true)}
            >
              <Menu />
            </Button>
            <span>Workspace</span>
            <ChevronRight size={14} />
            <strong>{current}</strong>
          </div>
          <div className="topbar-right">
            <span className={`save-indicator ${saved ? "" : "save-error"}`}>
              <span className="status-dot" />
              {ready
                ? saved
                  ? "All changes saved"
                  : "Server unavailable · last change not saved"
                : "Loading workspace"}
            </span>
            <span className="topbar-divider" />
            <span className="avatar avatar-light" title={user.email}>
              {initials}
            </span>
          </div>
        </header>
        <main className="main-content">{children}</main>
        <footer className="workspace-footer">
          <span>Xstarf StudyLab</span>
          <span>Built for learning. Kept private.</span>
        </footer>
      </div>
    </div>
  );
}
