import { NavLink, Outlet } from "react-router-dom";
import { ThemeToggle } from "./ThemeToggle";

const NAV_GROUPS = [
  {
    label: "Monitor",
    links: [{ to: "/", label: "Overview", end: true as const }],
  },
  {
    label: "People",
    links: [
      { to: "/workforce", label: "Workforce" },
      { to: "/organization", label: "Organization" },
      { to: "/talent", label: "Talent" },
    ],
  },
  {
    label: "Cost",
    links: [
      { to: "/compensation", label: "Compensation" },
      { to: "/payroll", label: "Payroll" },
      { to: "/time", label: "Time & Attendance" },
    ],
  },
  {
    label: "Intelligence",
    links: [{ to: "/ask", label: "Ask AI" }],
  },
];

export function Layout() {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <h1 className="brand">HR Analytics</h1>
          <p className="brand-sub">Executive intelligence</p>
        </div>
        <nav className="nav" aria-label="Primary">
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className="nav-group">
              <p className="nav-group-label">{group.label}</p>
              {group.links.map((link) => (
                <NavLink
                  key={link.to}
                  to={link.to}
                  end={"end" in link ? link.end : undefined}
                  className={({ isActive }) => (isActive ? "active" : "")}
                >
                  {link.label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <ThemeToggle />
        </header>
        <main className="main">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
