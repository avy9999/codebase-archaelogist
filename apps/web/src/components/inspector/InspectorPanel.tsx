import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  ChevronRight,
  Code2,
  Copy,
  Check,
  FileCode2,
  Focus,
  GitFork,
  Search,
  X,
} from 'lucide-react';
import { useDebounce } from '../../hooks/useDebounce';
import { api } from '../../lib/api';
import type {
  InspectorTab,
  NodeDetailResponse,
  NodeImpactResponse,
  Repository,
  RepositoryInsights,
  SearchResultItem,
} from '../../types/api';

interface InspectorPanelProps {
  repo: Repository | null;
  insights: RepositoryInsights | null;
  selectedNodeId: string | null;
  inspectorTab: InspectorTab;
  isOpenMobile: boolean;
  onCloseMobile: () => void;
  onChangeTab: (tab: InspectorTab) => void;
  onSelectNode: (nodeId: string, openInGraph?: boolean) => void;
  onFocusNode: (nodeId: string) => void;
  onExpandFileSymbols: (fileId: string) => void;
  onOpenSource: (path: string, startLine?: number | null, endLine?: number | null) => void;
  onShowImpactGraph: (nodeId: string) => void;
}

export function InspectorPanel({
  repo,
  insights,
  selectedNodeId,
  inspectorTab,
  isOpenMobile,
  onCloseMobile,
  onChangeTab,
  onSelectNode,
  onFocusNode,
  onExpandFileSymbols,
  onOpenSource,
  onShowImpactGraph,
}: InspectorPanelProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const debouncedQuery = useDebounce(searchQuery, 180);
  const [searchResults, setSearchResults] = useState<SearchResultItem[]>([]);
  const [searchOpen, setSearchOpen] = useState(false);

  const [detail, setDetail] = useState<NodeDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [impact, setImpact] = useState<NodeImpactResponse | null>(null);
  const [impactLoading, setImpactLoading] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    if (!repo || !debouncedQuery.trim()) {
      setSearchResults([]);
      return;
    }
    let cancelled = false;
    api
      .search(repo.id, debouncedQuery)
      .then((res) => {
        if (!cancelled) {
          setSearchResults(res.results);
          setSearchOpen(true);
        }
      })
      .catch(() => {
        if (!cancelled) setSearchResults([]);
      });
    return () => {
      cancelled = true;
    };
  }, [repo, debouncedQuery]);

  useEffect(() => {
    if (!selectedNodeId) {
      setDetail(null);
      setImpact(null);
      setDetailError(null);
      return;
    }
    let cancelled = false;
    setDetailLoading(true);
    setDetailError(null);
    api
      .getNodeDetail(selectedNodeId)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch((err: Error) => {
        if (!cancelled) setDetailError(err.message);
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });

    setImpactLoading(true);
    api
      .getNodeImpact(selectedNodeId)
      .then((res) => {
        if (!cancelled) setImpact(res);
      })
      .catch(() => {
        if (!cancelled) setImpact(null);
      })
      .finally(() => {
        if (!cancelled) setImpactLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedNodeId]);

  const handleCopy = (key: string, text: string) => {
    navigator.clipboard?.writeText(text).catch(() => {});
    setCopiedKey(key);
    window.setTimeout(() => setCopiedKey(null), 1400);
  };

  return (
    <aside className={`inspector-pane ${isOpenMobile ? 'open' : ''}`} aria-label="Inspector panel">
      <div className="inspector-header">
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
          <span className="section-title" style={{ margin: 0 }}>Inspector</span>
          <button
            type="button"
            className="btn btn-icon inspector-toggle-mobile"
            onClick={onCloseMobile}
            aria-label="Close inspector"
          >
            <X size={14} />
          </button>
        </div>

        <div className="search-box">
          <Search size={13} />
          <input
            type="text"
            className="search-input"
            placeholder="Search files, classes, functions…"
            value={searchQuery}
            disabled={!repo}
            onChange={(e) => setSearchQuery(e.target.value)}
            onFocus={() => {
              if (searchResults.length > 0) setSearchOpen(true);
            }}
            onBlur={() => {
              window.setTimeout(() => setSearchOpen(false), 180);
            }}
          />
          {searchQuery && (
            <button
              type="button"
              className="search-clear"
              aria-label="Clear search"
              onClick={() => {
                setSearchQuery('');
                setSearchResults([]);
                setSearchOpen(false);
              }}
            >
              <X size={12} />
            </button>
          )}
          {searchOpen && searchQuery.trim() && (
            <div className="search-results" role="listbox">
              {searchResults.length === 0 ? (
                <div className="subtle" style={{ padding: '8px 10px', fontSize: 12 }}>
                  No indexed files or symbols match “{searchQuery}”.
                </div>
              ) : (
                searchResults.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className="search-result-row"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      onSelectNode(item.id, true);
                      setSearchOpen(false);
                    }}
                  >
                    <div className="list-row-main">
                      <span className="list-row-title">{item.label}</span>
                      <span className="list-row-sub">
                        {item.path || item.qualified_name || item.node_type}
                        {item.start_line ? `:${item.start_line}` : ''}
                      </span>
                    </div>
                    <span className="pill">{item.node_type}</span>
                  </button>
                ))
              )}
            </div>
          )}
        </div>
      </div>

      <div className="inspector-tabs" role="tablist">
        {(['overview', 'details', 'impact'] as InspectorTab[]).map((tab) => (
          <button
            key={tab}
            type="button"
            role="tab"
            aria-selected={inspectorTab === tab}
            className={`inspector-tab ${inspectorTab === tab ? 'active' : ''}`}
            onClick={() => onChangeTab(tab)}
          >
            {tab[0].toUpperCase() + tab.slice(1)}
          </button>
        ))}
      </div>

      <div className="inspector-body">
        {!repo ? (
          <div className="muted" style={{ fontSize: 12 }}>
            Import a repository to inspect its structure, symbols, and dependency relationships.
          </div>
        ) : inspectorTab === 'overview' ? (
          <>
            <div className="section">
              <div className="section-title">Repository Summary</div>
              <div className="kv-grid">
                <div className="kv-card">
                  <div className="kv-label">Files Indexed</div>
                  <div className="kv-value">{insights?.summary.total_files ?? repo.counts?.files ?? 0}</div>
                </div>
                <div className="kv-card">
                  <div className="kv-label">Languages</div>
                  <div className="kv-value">{repo.primary_languages.length}</div>
                </div>
                <div className="kv-card">
                  <div className="kv-label">Symbols</div>
                  <div className="kv-value">{insights?.summary.total_symbols ?? repo.counts?.symbols ?? 0}</div>
                </div>
                <div className="kv-card">
                  <div className="kv-label">Relationships</div>
                  <div className="kv-value">{insights?.summary.total_relationships ?? repo.counts?.relationships ?? 0}</div>
                </div>
              </div>
            </div>

            {repo.primary_languages.length > 0 && (
              <div className="section">
                <div className="section-title">Detected Languages</div>
                <div className="list-box">
                  {repo.primary_languages.map((lang) => (
                    <div key={lang.language} className="list-row">
                      <span className="mono">{lang.language}</span>
                      <span className="subtle mono">
                        {lang.file_count} files ({lang.percentage}%)
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {insights && insights.entry_points.length > 0 && (
              <div className="section">
                <div className="section-title">Candidate Entry Points</div>
                <div className="list-box">
                  {insights.entry_points.map((ep) => (
                    <button
                      key={ep.node_id}
                      type="button"
                      className="list-row"
                      onClick={() => onSelectNode(ep.node_id, true)}
                    >
                      <div className="list-row-main">
                        <span className="list-row-title">{ep.path}</span>
                        <span className="list-row-sub">{ep.reason}</span>
                      </div>
                      <ChevronRight size={13} className="subtle" />
                    </button>
                  ))}
                </div>
              </div>
            )}

            {insights && (insights.circular_import_groups.length > 0 || insights.unresolved_imports.length > 0 || insights.parse_errors.length > 0) && (
              <div className="section">
                <div className="section-title">Warnings</div>
                <div className="list-box">
                  {insights.circular_import_groups.length > 0 && (
                    <div className="list-row">
                      <span style={{ color: 'var(--warn)', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                        <AlertTriangle size={12} />
                        Circular import groups
                      </span>
                      <span className="pill pill-warn">{insights.circular_import_groups.length}</span>
                    </div>
                  )}
                  {insights.unresolved_imports.length > 0 && (
                    <div className="list-row">
                      <span style={{ color: 'var(--warn)', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                        <AlertTriangle size={12} />
                        Unresolved internal imports
                      </span>
                      <span className="pill pill-warn">{insights.unresolved_imports.length}</span>
                    </div>
                  )}
                  {insights.parse_errors.length > 0 && (
                    <div className="list-row">
                      <span style={{ color: 'var(--danger)', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                        <AlertTriangle size={12} />
                        Syntax parse warnings
                      </span>
                      <span className="pill pill-danger">{insights.parse_errors.length}</span>
                    </div>
                  )}
                </div>
              </div>
            )}
          </>
        ) : inspectorTab === 'details' ? (
          !selectedNodeId ? (
            <div className="callout">
              Select a node in the graph, file tree, symbol table, or search results to inspect its details and dependencies.
            </div>
          ) : detailLoading ? (
            <div className="muted">Loading node details…</div>
          ) : detailError ? (
            <div className="callout danger">{detailError}</div>
          ) : detail ? (
            <>
              {detail.breadcrumb.length > 0 && (
                <div className="breadcrumb">
                  {detail.breadcrumb.map((part, idx) => (
                    <span key={`${part}-${idx}`} style={{ display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                      {idx > 0 && <ChevronRight size={11} />}
                      <span className={idx === detail.breadcrumb.length - 1 ? 'last' : ''}>{part}</span>
                    </span>
                  ))}
                </div>
              )}

              <div className="section">
                <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 8 }}>
                  <div style={{ minWidth: 0 }}>
                    <div className="mono" style={{ fontSize: 14, fontWeight: 600, wordBreak: 'break-word' }}>
                      {detail.node.label}
                    </div>
                    {detail.node.qualified_name && detail.node.qualified_name !== detail.node.label && (
                      <div className="mono subtle" style={{ fontSize: 11, wordBreak: 'break-word' }}>
                        {detail.node.qualified_name}
                      </div>
                    )}
                  </div>
                  <span className="pill pill-accent">{detail.node.node_type}</span>
                </div>

                {detail.node.docstring_summary && (
                  <div className="callout" style={{ marginTop: 4 }}>
                    {detail.node.docstring_summary}
                  </div>
                )}

                {detail.node.parse_error && (
                  <div className="callout danger">
                    <strong>Syntax warning:</strong> {detail.node.parse_error}
                  </div>
                )}

                {detail.node.is_entry_point && (
                  <div className="callout" style={{ borderLeftColor: 'var(--accent)' }}>
                    <strong>Entry point candidate:</strong> {detail.node.entry_point_reason}
                  </div>
                )}

                <div className="action-row" style={{ marginTop: 4 }}>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => handleCopy('name', detail.node.path || detail.node.qualified_name || detail.node.label)}
                  >
                    {copiedKey === 'name' ? <Check size={12} /> : <Copy size={12} />}
                    {copiedKey === 'name' ? 'Copied' : 'Copy path'}
                  </button>

                  {detail.node.path && detail.node.node_type !== 'directory' && detail.node.node_type !== 'repository' && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() =>
                        onOpenSource(detail.node.path!, detail.node.start_line, detail.node.end_line)
                      }
                    >
                      <Code2 size={12} />
                      View source
                    </button>
                  )}

                  <button type="button" className="btn btn-sm" onClick={() => onFocusNode(detail.node.id)}>
                    <Focus size={12} />
                    Focus
                  </button>

                  <button type="button" className="btn btn-sm" onClick={() => onShowImpactGraph(detail.node.id)}>
                    <GitFork size={12} />
                    Neighbourhood
                  </button>

                  {detail.node.node_type === 'file' && detail.node.symbol_count > 0 && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => onExpandFileSymbols(detail.node.id)}
                    >
                      Reveal symbols ({detail.node.symbol_count})
                    </button>
                  )}

                  {detail.containing_file && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => onSelectNode(detail.containing_file!.id, true)}
                    >
                      <FileCode2 size={12} />
                      Open file
                    </button>
                  )}
                </div>
              </div>

              <div className="kv-grid">
                {detail.node.line_count != null && (
                  <div className="kv-card">
                    <div className="kv-label">Lines</div>
                    <div className="kv-value">{detail.node.line_count}</div>
                  </div>
                )}
                {detail.node.start_line != null && (
                  <div className="kv-card">
                    <div className="kv-label">Line Range</div>
                    <div className="kv-value">
                      L{detail.node.start_line}–{detail.node.end_line ?? detail.node.start_line}
                    </div>
                  </div>
                )}
                <div className="kv-card">
                  <div className="kv-label">Inbound</div>
                  <div className="kv-value">{detail.inbound.length}</div>
                </div>
                <div className="kv-card">
                  <div className="kv-label">Outbound</div>
                  <div className="kv-value">{detail.outbound.length}</div>
                </div>
              </div>

              {detail.symbols.length > 0 && (
                <div className="section">
                  <div className="section-title">
                    <span>Defined Symbols</span>
                    <span className="mono">{detail.symbols.length}</span>
                  </div>
                  <div className="list-box">
                    {detail.symbols.map((sym) => (
                      <button
                        key={sym.id}
                        type="button"
                        className="list-row"
                        onClick={() => onSelectNode(sym.id)}
                      >
                        <div className="list-row-main">
                          <span className="list-row-title">{sym.label}</span>
                          <span className="list-row-sub">L{sym.start_line}–{sym.end_line}</span>
                        </div>
                        <span className="pill">{sym.node_type}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="section">
                <div className="section-title">
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                    <ArrowDownLeft size={12} /> Inbound Dependents
                  </span>
                  <span className="mono">{detail.inbound.length}</span>
                </div>
                {detail.inbound.length === 0 ? (
                  <div className="subtle" style={{ fontSize: 11.5 }}>None detected.</div>
                ) : (
                  <div className="list-box">
                    {detail.inbound.map((rel) => (
                      <button
                        key={rel.edge_id}
                        type="button"
                        className="list-row"
                        onClick={() => onSelectNode(rel.node_id, true)}
                      >
                        <div className="list-row-main">
                          <span className="list-row-title">{rel.label}</span>
                          <span className="list-row-sub">
                            {rel.path || rel.node_type}
                            {rel.lines.length > 0 ? ` · L${rel.lines.join(', ')}` : ''}
                          </span>
                        </div>
                        <span className="pill">{rel.relationship_type}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="section">
                <div className="section-title">
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                    <ArrowUpRight size={12} /> Outbound Dependencies
                  </span>
                  <span className="mono">{detail.outbound.length}</span>
                </div>
                {detail.outbound.length === 0 ? (
                  <div className="subtle" style={{ fontSize: 11.5 }}>None detected.</div>
                ) : (
                  <div className="list-box">
                    {detail.outbound.map((rel) => (
                      <button
                        key={rel.edge_id}
                        type="button"
                        className="list-row"
                        onClick={() => onSelectNode(rel.node_id, true)}
                      >
                        <div className="list-row-main">
                          <span className="list-row-title">{rel.label}</span>
                          <span className="list-row-sub">
                            {rel.path || rel.resolution_status}
                            {rel.lines.length > 0 ? ` · L${rel.lines.join(', ')}` : ''}
                          </span>
                        </div>
                        <span className="pill">{rel.relationship_type}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {detail.unresolved_imports.length > 0 && (
                <div className="section">
                  <div className="section-title">Unresolved Internal Imports</div>
                  <div className="list-box">
                    {detail.unresolved_imports.map((u, idx) => (
                      <div key={`${u.module}-${u.line}-${idx}`} className="list-row">
                        <div className="list-row-main">
                          <span className="list-row-title" style={{ color: 'var(--warn)' }}>{u.raw_statement}</span>
                          <span className="list-row-sub">L{u.line} · {u.reason}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          ) : null
        ) : !selectedNodeId ? (
          <div className="callout">
            Select a file or symbol to compute its direct and transitive dependants and dependencies.
          </div>
        ) : impactLoading ? (
          <div className="muted">Computing static impact…</div>
        ) : impact ? (
          <>
            <div className="callout warn">{impact.disclaimer}</div>

            <div className="section">
              <div className="section-title">Scoped File</div>
              <div className="mono" style={{ fontSize: 12 }}>{impact.scoped_to_path}</div>
            </div>

            <div className="section">
              <div className="section-title">
                <span>Direct Dependants</span>
                <span className="mono">{impact.direct_dependants.length}</span>
              </div>
              {impact.direct_dependants.length === 0 ? (
                <div className="subtle" style={{ fontSize: 11.5 }}>No files directly import this module.</div>
              ) : (
                <div className="list-box">
                  {impact.direct_dependants.map((f) => (
                    <button key={f.node_id} type="button" className="list-row" onClick={() => onSelectNode(f.node_id, true)}>
                      <span className="list-row-title">{f.path || f.label}</span>
                      <ChevronRight size={12} className="subtle" />
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="section">
              <div className="section-title">
                <span>Transitive Dependants</span>
                <span className="mono">{impact.transitive_dependants.length}</span>
              </div>
              {impact.transitive_dependants.length === 0 ? (
                <div className="subtle" style={{ fontSize: 11.5 }}>No indirect dependants detected.</div>
              ) : (
                <div className="list-box">
                  {impact.transitive_dependants.map((f) => (
                    <button key={f.node_id} type="button" className="list-row" onClick={() => onSelectNode(f.node_id, true)}>
                      <span className="list-row-title">{f.path || f.label}</span>
                      <ChevronRight size={12} className="subtle" />
                    </button>
                  ))}
                </div>
              )}
            </div>

            {impact.example_chains.length > 0 && (
              <div className="section">
                <div className="section-title">Example Dependency Chains</div>
                <div className="list-box">
                  {impact.example_chains.map((chain, i) => (
                    <div key={i} className="list-row">
                      <span className="list-row-sub" style={{ whiteSpace: 'normal', wordBreak: 'break-word' }}>
                        {chain.join(' → ')}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="section">
              <div className="section-title">
                <span>Direct Dependencies</span>
                <span className="mono">{impact.direct_dependencies.length}</span>
              </div>
              {impact.direct_dependencies.length === 0 ? (
                <div className="subtle" style={{ fontSize: 11.5 }}>No internal dependencies.</div>
              ) : (
                <div className="list-box">
                  {impact.direct_dependencies.map((f) => (
                    <button key={f.node_id} type="button" className="list-row" onClick={() => onSelectNode(f.node_id, true)}>
                      <span className="list-row-title">{f.path || f.label}</span>
                      <ChevronRight size={12} className="subtle" />
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="section">
              <div className="section-title">
                <span>Transitive Dependencies</span>
                <span className="mono">{impact.transitive_dependencies.length}</span>
              </div>
              {impact.transitive_dependencies.length === 0 ? (
                <div className="subtle" style={{ fontSize: 11.5 }}>None beyond direct imports.</div>
              ) : (
                <div className="list-box">
                  {impact.transitive_dependencies.map((f) => (
                    <button key={f.node_id} type="button" className="list-row" onClick={() => onSelectNode(f.node_id, true)}>
                      <span className="list-row-title">{f.path || f.label}</span>
                      <ChevronRight size={12} className="subtle" />
                    </button>
                  ))}
                </div>
              )}
            </div>
          </>
        ) : (
          <div className="subtle">Impact data unavailable for this node type.</div>
        )}
      </div>
    </aside>
  );
}
