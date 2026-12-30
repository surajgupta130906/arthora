import { ThemeToggle } from "./MotionControls";
import { memo, useState, Fragment, type ReactNode } from "react";
import { ArrowLeft, ArrowLeftRight, Landmark, Menu, RefreshCw, ShieldCheck, UserRound, X, type LucideIcon } from "lucide-react";

export interface ShellLink<T extends string> {
  id: T;
  label: string;
  icon: LucideIcon;
}

export function AppShell<T extends string>({ links, active, onNavigate, back, previous, workspaceName, workspaceDetail,
  finder, demo, dark, onToggleTheme, onHome, onRefresh, refreshing = false, onProfile, profileName, children }: {
  finder: ReactNode; back?: () => void; previous?: string;
  links: ShellLink<T>[]; active: T; onNavigate: (page: T) => void;
  workspaceName: string; workspaceDetail: string; demo?: boolean; dark: boolean;
  onToggleTheme: () => void; onHome: () => void; onRefresh?: () => void; refreshing?: boolean;
  onProfile?: () => void; profileName?: string; children: ReactNode;
}) {
  const [menu, setMenu] = useState(false);
  const current = links.find(link => link.id === active)?.label ?? active;
  const destination = links.find(link => link.id === previous)?.label ?? previous;
  function navigate(page: T) { onNavigate(page); setMenu(false); }
  return <div className="workspace" onKeyDown={e => {
    if (e.key === "Escape" && menu) { setMenu(false); e.currentTarget.querySelector<HTMLButtonElement>(".mobile-toggle")?.focus(); }
  }}>
    {menu && <button className="mobile-overlay" aria-label="Close navigation" onClick={() => setMenu(false)} />}
    <aside className={`sidebar ${menu ? "sidebar-open" : ""}`}>
      <div className="brand"><img src="/arthora.svg" alt=""/> ARTHORA</div>
      <div className="workspace-label">
        <div className="company-icon"><Landmark size={20}/></div>
        <div className="workspace-label-text"><strong title={workspaceName}>{workspaceName}</strong><small>{workspaceDetail}</small></div>
      </div>
      <nav aria-label="Workspace navigation">{links.map(({ id, label, icon: Icon }) => <Fragment key={id}>
        {(id === "Overview" || id === "Forecast" || id === "Profile") &&
          <div className="nav-caption">{id === "Overview" ? "Workspace" : id === "Forecast" ? "Planning" : "Settings"}</div>}
        <button key={id} className={`nav-item ${active === id ? "active" : ""}`}
          aria-current={active === id ? "page" : undefined} onClick={() => navigate(id)}>
          <Icon size={19}/>{label}
        </button></Fragment>)}</nav>
      <div className="sidebar-bottom">
        <div className="demo-notice">
          <ShieldCheck size={20}/>
          <strong>{demo ? "Demo environment" : "Business workspace"}</strong>
          <p>{demo ? "Explore fictional financial records." : "Your business records and planning tools."}</p>
        </div>
        <button className="nav-item" onClick={onHome}><ArrowLeftRight size={18}/> Back to home</button>
        <small>ARTHORA · Financial Intelligence</small>
      </div>
    </aside>
    <main className="main-content">
      <header className="topbar">
        <div className="header-actions">
          <button className="icon-button mobile-toggle" onClick={() => setMenu(!menu)} aria-label="Toggle navigation" aria-expanded={menu}>
            {menu ? <X size={20}/> : <Menu size={20}/>}
          </button>
          {back && <button className="section-back" onClick={back} title={"Back to " + destination}>
            <ArrowLeft size={16} aria-hidden/> Back<span> to {destination}</span>
          </button>}
          <span className="breadcrumb">{back ? current : "Workspace / " + current}</span>
        </div>
        <div className="header-actions">
          {finder}
          {demo && <span className="demo-badge"><span className="live-dot"/> Demo mode</span>}
          {onProfile && <button className="shell-profile" onClick={onProfile} title={profileName || "Profile"} aria-label={profileName || "Profile"}>
            <UserRound size={17} aria-hidden/><span>{profileName || "Profile"}</span>
          </button>}
          {onRefresh && <button className="icon-button" onClick={onRefresh} disabled={refreshing} aria-label="Refresh data" aria-busy={refreshing}><RefreshCw size={18}/></button>}
          <ThemeToggle dark={dark} toggle={onToggleTheme}/>
        </div>
      </header>
      {children}
    </main>
  </div>;
}

// Keep the actual form controls and chart instances. While hidden, defer new
// props (including ledger revisions) until the section becomes visible again.
export const WorkspaceSection = memo(function WorkspaceSection({ active, children }: {
  active: boolean; children: ReactNode;
}) {
  return <div hidden={!active} style={{ display: active ? "contents" : "none" }}>{children}</div>;
}, (previous, next) => !previous.active && !next.active);
