import { useCallback, useEffect, useState } from 'react';
import { ReactFlowProvider } from '@xyflow/react';
import { Compass, FolderArchive, GitBranch, Sparkles, X } from 'lucide-react';
import { GraphCanvas } from './components/graph/GraphCanvas';
import { InspectorPanel } from './components/inspector/InspectorPanel';
import { SourceViewerModal } from './components/inspector/SourceViewerModal';
import { StatusStrip } from './components/navigation/StatusStrip';
import { TopNav } from './components/navigation/TopNav';
import { JobProgressBanner } from './features/analysis/JobProgressBanner';
import { FilesView } from './features/files/FilesView';
import { InsightsView } from './features/insights/InsightsView';
import { ImportModal } from './features/repositories/ImportModal';
import { SymbolsView } from './features/symbols/SymbolsView';
import { useJobPolling } from './hooks/useJobPolling';
import { api } from './lib/api';
import type {
  AnalysisJob,
  FilesResponse,
  GraphResponse,
  GraphViewMode,
  ImportCreatedResponse,
  InspectorTab,
  LayoutDirection,
  Repository,
  RepositoryInsights,
  WorkspaceTab,
} from './types/api';

interface SourceModalState {
  path: string;
  startLine?: number | null;
  endLine?: number | null;
}

export function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [activeRepoId, setActiveRepoId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('graph');
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>('overview');
  const [inspectorMobileOpen, setInspectorMobileOpen] = useState(false);

  const [importOpen, setImportOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [sourceModal, setSourceModal] = useState<SourceModalState | null>(null);
  const [globalError, setGlobalError] = useState<string | null>(null);

  const [pollingJobId, setPollingJobId] = useState<string | null>(null);
  const [visibleJobBanner, setVisibleJobBanner] = useState<AnalysisJob | null>(null);

  const [graphView, setGraphView] = useState<GraphViewMode>('file');
  const [layoutDirection, setLayoutDirection] = useState<LayoutDirection>('TB');
  const [focusMode, setFocusMode] = useState(false);
  const [includeExternal, setIncludeExternal] = useState(true);
  const [directoryFilter, setDirectoryFilter] = useState('');
  const [edgeTypeFilter, setEdgeTypeFilter] = useState<string[]>([]);
  const [impactDepth, setImpactDepth] = useState(1);
  const [expandedFileIds, setExpandedFileIds] = useState<string[]>([]);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [graphLoading, setGraphLoading] = useState(false);
  const [files, setFiles] = useState<FilesResponse | null>(null);
  const [filesLoading, setFilesLoading] = useState(false);
  const [insights, setInsights] = useState<RepositoryInsights | null>(null);
  const [insightsLoading, setInsightsLoading] = useState(false);
  const [dataVersion, setDataVersion] = useState(0);

  const activeRepo = repositories.find((r) => r.id === activeRepoId) ?? null;

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  const refreshRepositories = useCallback(async (selectId?: string | null) => {
    try {
      const list = await api.listRepositories();
      setRepositories(list);
      if (selectId !== undefined) {
        setActiveRepoId(selectId);
      } else if (list.length > 0 && !activeRepoId) {
        setActiveRepoId(list[0].id);
      }
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : 'Unable to reach API server.');
    }
  }, [activeRepoId]);

  useEffect(() => {
    void refreshRepositories();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const polledJob = useJobPolling(
    pollingJobId,
    async (doneJob) => {
      setVisibleJobBanner(doneJob);
      setPollingJobId(null);
      await refreshRepositories(doneJob.repository_id);
      setDataVersion((v) => v + 1);
    },
    async (failedJob) => {
      setVisibleJobBanner(failedJob);
      setPollingJobId(null);
      await refreshRepositories(failedJob.repository_id);
    }
  );

  const currentBannerJob = polledJob ?? visibleJobBanner;
  const isAnalysing = Boolean(pollingJobId && (!polledJob || polledJob.status === 'running' || polledJob.status === 'queued'));

  // Load files & insights when active repo is ready
  useEffect(() => {
    if (!activeRepo || activeRepo.status !== 'ready') {
      setFiles(null);
      setInsights(null);
      return;
    }
    let cancelled = false;
    setFilesLoading(true);
    setInsightsLoading(true);
    api
      .getFiles(activeRepo.id)
      .then((res) => {
        if (!cancelled) setFiles(res);
      })
      .catch(() => {
        if (!cancelled) setFiles(null);
      })
      .finally(() => {
        if (!cancelled) setFilesLoading(false);
      });

    api
      .getInsights(activeRepo.id)
      .then((res) => {
        if (!cancelled) setInsights(res);
      })
      .catch(() => {
        if (!cancelled) setInsights(null);
      })
      .finally(() => {
        if (!cancelled) setInsightsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activeRepo?.id, activeRepo?.status, dataVersion]);

  // Load graph data for active view & filters
  useEffect(() => {
    if (!activeRepo || activeRepo.status !== 'ready') {
      setGraph(null);
      return;
    }
    let cancelled = false;
    setGraphLoading(true);
    api
      .getGraph(activeRepo.id, {
        view: graphView,
        nodeId: selectedNodeId,
        includeExternal,
        edgeTypes: edgeTypeFilter,
        directory: directoryFilter || undefined,
        depth: impactDepth,
        expandFiles: expandedFileIds,
      })
      .then((res) => {
        if (!cancelled) setGraph(res);
      })
      .catch((err: Error) => {
        if (!cancelled) setGlobalError(err.message);
      })
      .finally(() => {
        if (!cancelled) setGraphLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [
    activeRepo?.id,
    activeRepo?.status,
    graphView,
    graphView === 'impact' ? selectedNodeId : null,
    includeExternal,
    directoryFilter,
    edgeTypeFilter,
    impactDepth,
    expandedFileIds,
    dataVersion,
  ]);

  const handleImported = async (created: ImportCreatedResponse) => {
    setImportOpen(false);
    setGlobalError(null);
    setSelectedNodeId(null);
    setExpandedFileIds([]);
    setDirectoryFilter('');
    setEdgeTypeFilter([]);
    setGraphView('file');
    setInspectorTab('overview');
    setActiveTab('graph');
    setVisibleJobBanner(created.job);
    setRepositories((prev) => [created.repository, ...prev.filter((r) => r.id !== created.repository.id)]);
    setActiveRepoId(created.repository.id);
    setPollingJobId(created.job.id);
  };

  const handleSelectRepo = (repoId: string) => {
    setActiveRepoId(repoId);
    setSelectedNodeId(null);
    setExpandedFileIds([]);
    setDirectoryFilter('');
    setEdgeTypeFilter([]);
    setGraphView('file');
    setInspectorTab('overview');
    setVisibleJobBanner(null);
    setPollingJobId(null);
    setGlobalError(null);
  };

  const handleSelectNode = (nodeId: string | null, openInGraph = false) => {
    setSelectedNodeId(nodeId);
    if (nodeId) {
      setInspectorTab('details');
      if (window.innerWidth <= 1024) {
        setInspectorMobileOpen(true);
      }
      if (openInGraph) {
        setActiveTab('graph');
      }
    }
  };

  const handleRerunAnalysis = async () => {
    if (!activeRepo) return;
    setGlobalError(null);
    try {
      const job = await api.rerunAnalysis(activeRepo.id);
      setVisibleJobBanner(job);
      setPollingJobId(job.id);
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : 'Failed to restart analysis.');
    }
  };

  const handleDeleteRepo = async () => {
    if (!activeRepo) return;
    const targetId = activeRepo.id;
    try {
      await api.deleteRepository(targetId);
      const next = repositories.filter((r) => r.id !== targetId);
      setRepositories(next);
      setActiveRepoId(next[0]?.id ?? null);
      setSelectedNodeId(null);
      setGraph(null);
      setFiles(null);
      setInsights(null);
      setVisibleJobBanner(null);
      setPollingJobId(null);
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : 'Could not delete repository.');
    }
  };

  const handleExpandFileSymbols = (fileId: string) => {
    setExpandedFileIds((prev) => (prev.includes(fileId) ? prev.filter((x) => x !== fileId) : [...prev, fileId]));
    setGraphView('file');
    setActiveTab('graph');
  };

  const handleShowImpactGraph = (nodeId: string) => {
    setSelectedNodeId(nodeId);
    setGraphView('impact');
    setActiveTab('graph');
    setInspectorTab('impact');
  };

  const handleResetFilters = () => {
    setIncludeExternal(true);
    setDirectoryFilter('');
    setEdgeTypeFilter([]);
    setExpandedFileIds([]);
    setFocusMode(false);
  };

  const handleQuickFixture = async () => {
    setGlobalError(null);
    try {
      const created = await api.importFixture('small_python_project');
      await handleImported(created);
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : 'Failed to load sample project.');
    }
  };

  return (
    <ReactFlowProvider>
      <div className="app-shell">
        <TopNav
          repositories={repositories}
          activeRepo={activeRepo}
          activeTab={activeTab}
          theme={theme}
          isAnalysing={isAnalysing}
          onSelectTab={setActiveTab}
          onSelectRepo={handleSelectRepo}
          onOpenImport={() => setImportOpen(true)}
          onRerunAnalysis={() => void handleRerunAnalysis()}
          onDeleteRepo={() => void handleDeleteRepo()}
          onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
          onOpenHelp={() => setHelpOpen(true)}
          onToggleInspectorMobile={() => setInspectorMobileOpen((v) => !v)}
        />

        {globalError && (
          <div className="job-banner" style={{ borderBottomColor: 'var(--danger)' }}>
            <span style={{ color: 'var(--danger)', fontSize: 12 }}>{globalError}</span>
            <button type="button" className="btn btn-sm" onClick={() => setGlobalError(null)}>
              Dismiss
            </button>
          </div>
        )}

        {currentBannerJob && (
          <JobProgressBanner
            job={currentBannerJob}
            onDismiss={() => setVisibleJobBanner(null)}
          />
        )}

        <main className="workspace">
          <div className="workspace-main">
            {!activeRepo ? (
              <div className="empty-workspace">
                <div className="empty-card">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <span className="brand-mark" style={{ width: 32, height: 32 }}>
                      <Compass size={17} />
                    </span>
                    <div>
                      <h1>Codebase Archaeologist</h1>
                      <div className="subtle mono" style={{ fontSize: 11 }}>
                        Understand the shape of a codebase before you start changing it.
                      </div>
                    </div>
                  </div>

                  <p>
                    Import any public HTTPS Git repository or upload a ZIP archive to build a deterministic map of
                    its files, symbols, import/include relationships, circular dependencies, and static impact chains.
                    Supports Python, C/C++, JavaScript/TypeScript, Java, Kotlin, C#, Go, Rust, Ruby, PHP, HTML, and CSS —
                    no AI API key required.
                  </p>

                  <div className="action-row">
                    <button type="button" className="btn btn-primary" onClick={() => setImportOpen(true)}>
                      <GitBranch size={14} /> Import Git URL
                    </button>
                    <button type="button" className="btn" onClick={() => setImportOpen(true)}>
                      <FolderArchive size={14} /> Upload ZIP
                    </button>
                    <button type="button" className="btn" onClick={() => void handleQuickFixture()}>
                      <Sparkles size={14} /> Load sample project
                    </button>
                  </div>

                  <div className="callout">
                    <strong>Security note:</strong> Imported code is treated strictly as data. Repository files are
                    never executed; parsing is performed statically inside isolated directories.
                  </div>
                </div>
              </div>
            ) : activeRepo.status === 'error' ? (
              <div className="empty-workspace">
                <div className="empty-card">
                  <h1 style={{ fontSize: 17 }}>Analysis Failed</h1>
                  <div className="callout danger">{activeRepo.error_message || 'Repository analysis encountered an error.'}</div>
                  <div className="action-row">
                    <button type="button" className="btn btn-primary" onClick={() => void handleRerunAnalysis()}>
                      Retry analysis
                    </button>
                    <button type="button" className="btn" onClick={() => setImportOpen(true)}>
                      Import another repository
                    </button>
                  </div>
                </div>
              </div>
            ) : activeTab === 'graph' ? (
              <GraphCanvas
                graph={graph}
                loading={graphLoading || isAnalysing}
                viewMode={graphView}
                selectedNodeId={selectedNodeId}
                focusMode={focusMode}
                includeExternal={includeExternal}
                directoryFilter={directoryFilter}
                availableDirectories={files?.directories ?? []}
                edgeTypeFilter={edgeTypeFilter}
                impactDepth={impactDepth}
                layoutDirection={layoutDirection}
                onSelectNode={(id) => handleSelectNode(id)}
                onChangeView={setGraphView}
                onToggleFocus={() => setFocusMode((v) => !v)}
                onToggleExternal={() => setIncludeExternal((v) => !v)}
                onChangeDirectory={setDirectoryFilter}
                onChangeEdgeTypes={setEdgeTypeFilter}
                onChangeImpactDepth={setImpactDepth}
                onChangeLayoutDirection={setLayoutDirection}
                onResetFilters={handleResetFilters}
              />
            ) : activeTab === 'files' ? (
              <FilesView
                files={files}
                loading={filesLoading}
                onSelectFile={(id) => handleSelectNode(id, false)}
                onOpenSource={(path) => setSourceModal({ path })}
              />
            ) : activeTab === 'symbols' ? (
              <SymbolsView
                repoId={activeRepo.id}
                onSelectSymbol={(id) => handleSelectNode(id, false)}
                onOpenSource={(path, startLine, endLine) => setSourceModal({ path, startLine, endLine })}
              />
            ) : (
              <InsightsView
                insights={insights}
                loading={insightsLoading}
                onSelectNode={(id, openInGraph) => handleSelectNode(id, openInGraph)}
              />
            )}
          </div>

          {activeRepo && (
            <InspectorPanel
              repo={activeRepo}
              insights={insights}
              selectedNodeId={selectedNodeId}
              inspectorTab={inspectorTab}
              isOpenMobile={inspectorMobileOpen}
              onCloseMobile={() => setInspectorMobileOpen(false)}
              onChangeTab={setInspectorTab}
              onSelectNode={handleSelectNode}
              onFocusNode={(id) => {
                setSelectedNodeId(id);
                setFocusMode(true);
                setActiveTab('graph');
              }}
              onExpandFileSymbols={handleExpandFileSymbols}
              onOpenSource={(path, startLine, endLine) => setSourceModal({ path, startLine, endLine })}
              onShowImpactGraph={handleShowImpactGraph}
            />
          )}
        </main>

        <StatusStrip repo={activeRepo} activeJob={currentBannerJob} />

        {importOpen && (
          <ImportModal onClose={() => setImportOpen(false)} onImported={(c) => void handleImported(c)} />
        )}

        {sourceModal && activeRepo && (
          <SourceViewerModal
            repoId={activeRepo.id}
            path={sourceModal.path}
            startLine={sourceModal.startLine}
            endLine={sourceModal.endLine}
            onClose={() => setSourceModal(null)}
          />
        )}

        {helpOpen && (
          <div className="modal-backdrop" onClick={() => setHelpOpen(false)}>
            <div className="modal-card" onClick={(e) => e.stopPropagation()}>
              <div className="modal-header">
                <div style={{ fontWeight: 600 }}>Scope &amp; Static Analysis Limitations</div>
                <button type="button" className="btn btn-icon" onClick={() => setHelpOpen(false)} aria-label="Close help">
                  <X size={15} />
                </button>
              </div>
              <div className="modal-body">
                <div className="section">
                  <div className="section-title">Supported Languages</div>
                  <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
                    Deterministic symbol and import/include extraction supports <strong>Python</strong> (built-in <code>ast</code>),
                    {' '}<strong>C / C++</strong>, <strong>JavaScript / TypeScript / JSX / TSX</strong>, <strong>Java</strong>,
                    {' '}<strong>Kotlin</strong>, <strong>C#</strong>, <strong>Go</strong>, <strong>Rust</strong>, <strong>Ruby</strong>,
                    {' '}<strong>PHP</strong>, <strong>HTML</strong>, and <strong>CSS</strong>. Other files remain indexed in the file tree.
                  </p>
                </div>
                <div className="section">
                  <div className="section-title">Known Limitations</div>
                  <ul style={{ margin: 0, paddingLeft: 18, color: 'var(--text-secondary)', display: 'grid', gap: 4 }}>
                    <li>Dynamic imports (e.g. <code>importlib.import_module</code>) may not be resolved.</li>
                    <li>An import edge proves a source-level import statement exists, not that it runs at runtime.</li>
                    <li>Unresolved internal imports are reported explicitly rather than guessed.</li>
                    <li>Impact analysis is a static approximation and does not guarantee breakage.</li>
                    <li>Isolated files are not labeled as &ldquo;dead code&rdquo; because tests or dynamic loaders may reference them.</li>
                  </ul>
                </div>
                <div className="section">
                  <div className="section-title">Safety Guarantees</div>
                  <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
                    Imported code is never executed. Only public HTTPS Git URLs and validated ZIP archives are accepted;
                    local paths, private IP targets, ZIP path traversal, and symlinks are blocked.
                  </p>
                </div>
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-primary" onClick={() => setHelpOpen(false)}>
                  Got it
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </ReactFlowProvider>
  );
}

export default App;
