import { memo, useState, type ReactNode } from "react";
import { Activity, ArrowLeft, ArrowLeftRight, Landmark, Menu, Moon, RefreshCw, ShieldCheck, Sun, X, type LucideIcon } from "lucide-react";

export interface ShellLink<T extends string> {
  id: T;
  label: string;
  icon: LucideIcon;
}

export function AppShell<T extends string>({ links, active, onNavigate, back, previous, workspaceName, workspaceDetail,
  demo, dark, onToggleTheme, onHome, onRefresh, refreshing = false, onProfile, profileName, children }: {
  back?: () => void; previous?: string;
  links: ShellLink<T>[]; active: T; onNavigate: (page: T) => void;
  workspaceName: string; workspaceDetail: string; demo?: boolean; dark: boolean;
  onToggleTheme: () => void; onHome: () => void; onRefresh?: () => void; refreshing?: boolean;
  onProfile?: () => void; profileName?: string; children: ReactNode;
}) {
  const [menu, setMenu] = useState(false);
  const current = links.find(link => link.id === active)?.label ?? active;
  const destination = links.find(link => link.id === previous)?.label ?? previous;
  function navigate(page: T) { onNavigate(page); setMenu(false); }
  return <div className="workspace">
    {menu && <button className="mobile-overlay" aria-label="Close navigation" onClick={() => setMenu(false)} />}
    <aside className={`sidebar ${menu ? "sidebar-open" : ""}`}>
      <div className="brand"><Activity size={27}/> ARTHORA</div>
      <div className="workspace-label">
        <div className="company-icon"><Landmark size={20}/></div>
        <div className="workspace-label-text"><strong>{workspaceName}</strong><small>{workspaceDetail}</small></div>
      </div>
      <div className="nav-caption">WORKSPACE</div>
      <nav aria-label="Workspace navigation">{links.map(({ id, label, icon: Icon }) =>
        <button key={id} className={`nav-item ${active === id ? "active" : ""}`}
          aria-current={active === id ? "page" : undefined} onClick={() => navigate(id)}>
          <Icon size={19}/>{label}
        </button>)}</nav>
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
          {demo && <span className="demo-badge"><span className="live-dot"/> Demo mode</span>}
          {onProfile && <button className="shell-profile" onClick={onProfile}>{profileName || "Profile"}</button>}
          {onRefresh && <button className="icon-button" onClick={onRefresh} disabled={refreshing} aria-label="Refresh data"><RefreshCw size={18}/></button>}
          <button className="icon-button" onClick={onToggleTheme} aria-label="Toggle theme">{dark ? <Sun size={19}/> : <Moon size={19}/>}</button>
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
