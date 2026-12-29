import { useState, useRef, useEffect } from 'react';
import {
  Compass,
  FolderTree,
  GitBranch,
  Network,
  Plus,
  RefreshCw,
  Settings,
  Sun,
  Moon,
  Trash2,
  Braces,
  Activity,
  ChevronDown,
  PanelRight,
  HelpCircle,
} from 'lucide-react';
import type { Repository, WorkspaceTab } from '../../types/api';

interface TopNavProps {
  repositories: Repository[];
  activeRepo: Repository | null;
  activeTab: WorkspaceTab;
  theme: 'dark' | 'light';
  isAnalysing: boolean;
  onSelectTab: (tab: WorkspaceTab) => void;
  onSelectRepo: (repoId: string) => void;
  onOpenImport: () => void;
  onRerunAnalysis: () => void;
  onDeleteRepo: () => void;
  onToggleTheme: () => void;
  onOpenHelp: () => void;
  onToggleInspectorMobile: () => void;
}

const TABS: { id: WorkspaceTab; label: string; icon: typeof Network }[] = [
  { id: 'graph', label: 'Graph', icon: Network },
  { id: 'files', label: 'Files', icon: FolderTree },
  { id: 'symbols', label: 'Symbols', icon: Braces },
  { id: 'insights', label: 'Insights', icon: Activity },
];

export function TopNav({
  repositories,
  activeRepo,
  activeTab,
  theme,
  isAnalysing,
  onSelectTab,
  onSelectRepo,
  onOpenImport,
  onRerunAnalysis,
  onDeleteRepo,
  onToggleTheme,
  onOpenHelp,
  onToggleInspectorMobile,
}: TopNavProps) {
  const [switcherOpen, setSwitcherOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const switcherRef = useRef<HTMLDivElement>(null);
  const settingsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (switcherRef.current && !switcherRef.current.contains(e.target as Node)) {
        setSwitcherOpen(false);
      }
      if (settingsRef.current && !settingsRef.current.contains(e.target as Node)) {
        setSettingsOpen(false);
      }
    };
    window.addEventListener('mousedown', handleClick);
    return () => window.removeEventListener('mousedown', handleClick);
  }, []);

  return (
    <header className="top-nav">
      <div className="top-nav-left">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <Compass size={14} />
          </span>
          <span>Codebase Archaeologist</span>
        </div>

        {activeRepo && (
          <>
            <span className="nav-divider" />
            <div className="repo-meta">
              <span className="repo-meta-name" title={activeRepo.name}>
                {activeRepo.name}
              </span>
              {activeRepo.branch && (
                <span className="branch-badge">
                  <GitBranch size={11} />
                  {activeRepo.branch}
                </span>
              )}
            </div>
          </>
        )}
      </div>

      <nav className="nav-tabs" aria-label="Workspace views">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            className={`nav-tab ${activeTab === id ? 'active' : ''}`}
            onClick={() => onSelectTab(id)}
          >
            <Icon size={14} />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      <div className="top-nav-right">
        <div className="dropdown" ref={switcherRef}>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setSwitcherOpen((v) => !v)}
            aria-label="Switch repository"
          >
            <span>Repos ({repositories.length})</span>
            <ChevronDown size={13} />
          </button>
          {switcherOpen && (
            <div className="dropdown-menu">
              {repositories.length === 0 ? (
                <div className="subtle" style={{ padding: '6px 8px', fontSize: 11.5 }}>
                  No repositories imported yet.
                </div>
              ) : (
                repositories.map((repo) => (
                  <button
                    key={repo.id}
                    type="button"
                    className="dropdown-item"
                    onClick={() => {
                      onSelectRepo(repo.id);
                      setSwitcherOpen(false);
                    }}
                  >
                    <span className="mono" style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {repo.name}
                    </span>
                    <span className="subtle" style={{ fontSize: 10.5 }}>
                      {repo.id === activeRepo?.id ? 'active' : repo.counts?.files ?? 0}
                    </span>
                  </button>
                ))
              )}
              <div style={{ borderTop: '1px solid var(--border)', margin: '4px 0' }} />
              <button
                type="button"
                className="dropdown-item"
                onClick={() => {
                  setSwitcherOpen(false);
                  onOpenImport();
                }}
              >
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: 'var(--accent)' }}>
                  <Plus size={13} />
                  Import repository…
                </span>
              </button>
            </div>
          )}
        </div>

        <button type="button" className="btn btn-primary btn-sm" onClick={onOpenImport}>
          <Plus size={13} />
          <span>Import</span>
        </button>

        {activeRepo && (
          <button
            type="button"
            className="btn btn-icon inspector-toggle-mobile"
            onClick={onToggleInspectorMobile}
            title="Toggle inspector"
            aria-label="Toggle inspector"
          >
            <PanelRight size={15} />
          </button>
        )}

        <div className="dropdown" ref={settingsRef}>
          <button
            type="button"
            className="btn btn-icon"
            onClick={() => setSettingsOpen((v) => !v)}
            title="Settings and help"
            aria-label="Settings and help"
          >
            <Settings size={15} />
          </button>
          {settingsOpen && (
            <div className="dropdown-menu">
              <button
                type="button"
                className="dropdown-item"
                onClick={() => {
                  onToggleTheme();
                  setSettingsOpen(false);
                }}
              >
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
                  {theme === 'dark' ? <Sun size={13} /> : <Moon size={13} />}
                  Switch to {theme === 'dark' ? 'light' : 'dark'} theme
                </span>
              </button>
              {activeRepo && (
                <>
                  <button
                    type="button"
                    className="dropdown-item"
                    disabled={isAnalysing}
                    onClick={() => {
                      onRerunAnalysis();
                      setSettingsOpen(false);
                    }}
                  >
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
                      <RefreshCw size={13} />
                      Re-run analysis
                    </span>
                  </button>
                  <button
                    type="button"
                    className="dropdown-item"
                    onClick={() => {
                      onDeleteRepo();
                      setSettingsOpen(false);
                    }}
                  >
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7, color: 'var(--danger)' }}>
                      <Trash2 size={13} />
                      Delete repository
                    </span>
                  </button>
                </>
              )}
              <div style={{ borderTop: '1px solid var(--border)', margin: '4px 0' }} />
              <button
                type="button"
                className="dropdown-item"
                onClick={() => {
                  onOpenHelp();
                  setSettingsOpen(false);
                }}
              >
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
                  <HelpCircle size={13} />
                  Scope &amp; limitations
                </span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
