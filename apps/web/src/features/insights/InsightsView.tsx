import { AlertTriangle, ChevronRight } from 'lucide-react';
import type { RepositoryInsights } from '../../types/api';

interface InsightsViewProps {
  insights: RepositoryInsights | null;
  loading: boolean;
  onSelectNode: (nodeId: string, openInGraph?: boolean) => void;
}

export function InsightsView({ insights, loading, onSelectNode }: InsightsViewProps) {
  if (loading) {
    return <div className="page-view muted">Computing repository insights…</div>;
  }
  if (!insights) {
    return <div className="page-view muted">No insights available yet.</div>;
  }

  return (
    <div className="page-view">
      <div className="page-header">
        <div>
          <h2 className="page-title">Static Insights</h2>
          <p className="page-subtitle">
            Graph-derived structural metrics computed directly from resolved imports and AST symbols
          </p>
        </div>
      </div>

      <div className="callout" style={{ marginBottom: 16 }}>
        {insights.methodology_note}
      </div>

      <div className="insights-grid">
        <div className="insight-card">
          <div className="insight-card-header">
            <span>Highly depended-on files</span>
            <span className="pill">{insights.most_imported_files.length}</span>
          </div>
          <div className="insight-card-body">
            {insights.most_imported_files.length === 0 ? (
              <div className="subtle" style={{ padding: 6 }}>No internal import edges found.</div>
            ) : (
              insights.most_imported_files.map((item) => (
                <button
                  key={item.node_id}
                  type="button"
                  className="list-row"
                  onClick={() => onSelectNode(item.node_id, true)}
                >
                  <span className="list-row-title">{item.path}</span>
                  <span className="pill pill-accent">{item.count} in</span>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="insight-card">
          <div className="insight-card-header">
            <span>Highest outbound dependencies</span>
            <span className="pill">{insights.highest_dependency_files.length}</span>
          </div>
          <div className="insight-card-body">
            {insights.highest_dependency_files.length === 0 ? (
              <div className="subtle" style={{ padding: 6 }}>No dependencies detected.</div>
            ) : (
              insights.highest_dependency_files.map((item) => (
                <button
                  key={item.node_id}
                  type="button"
                  className="list-row"
                  onClick={() => onSelectNode(item.node_id, true)}
                >
                  <div className="list-row-main">
                    <span className="list-row-title">{item.path}</span>
                    <span className="list-row-sub">
                      {item.internal_count} internal · {item.external_count} external
                    </span>
                  </div>
                  <span className="pill">{item.count} out</span>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="insight-card">
          <div className="insight-card-header">
            <span>Circular import groups</span>
            <span className={`pill ${insights.circular_import_groups.length > 0 ? 'pill-warn' : ''}`}>
              {insights.circular_import_groups.length}
            </span>
          </div>
          <div className="insight-card-body">
            {insights.circular_import_groups.length === 0 ? (
              <div className="subtle" style={{ padding: 6 }}>No strongly connected import cycles detected.</div>
            ) : (
              insights.circular_import_groups.map((group, idx) => (
                <div key={idx} className="callout warn" style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <div style={{ fontWeight: 600, fontSize: 11.5 }}>Cycle group #{idx + 1} ({group.size} files)</div>
                  {group.files.map((f) => (
                    <button
                      key={f.node_id}
                      type="button"
                      className="list-row"
                      onClick={() => onSelectNode(f.node_id, true)}
                    >
                      <span className="list-row-title">{f.path}</span>
                      <ChevronRight size={12} className="subtle" />
                    </button>
                  ))}
                </div>
              ))
            )}
          </div>
        </div>

        <div className="insight-card">
          <div className="insight-card-header">
            <span>Unresolved internal imports</span>
            <span className={`pill ${insights.unresolved_imports.length > 0 ? 'pill-warn' : ''}`}>
              {insights.unresolved_imports.length}
            </span>
          </div>
          <div className="insight-card-body">
            {insights.unresolved_imports.length === 0 ? (
              <div className="subtle" style={{ padding: 6 }}>All internal imports resolved cleanly.</div>
            ) : (
              insights.unresolved_imports.map((u, idx) => (
                <button
                  key={`${u.source_file}-${u.line}-${idx}`}
                  type="button"
                  className="list-row"
                  onClick={() => onSelectNode(u.source_node_id, true)}
                >
                  <div className="list-row-main">
                    <span className="list-row-title">{u.source_file}:{u.line}</span>
                    <span className="list-row-sub" style={{ color: 'var(--warn)' }}>{u.raw_statement}</span>
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="insight-card">
          <div className="insight-card-header">
            <span>Isolated source files</span>
            <span className="pill">{insights.isolated_files.length}</span>
          </div>
          <div className="insight-card-body">
            {insights.isolated_files.length === 0 ? (
              <div className="subtle" style={{ padding: 6 }}>Every source file has at least one import/include relationship.</div>
            ) : (
              insights.isolated_files.map((f) => (
                <button
                  key={f.node_id}
                  type="button"
                  className="list-row"
                  onClick={() => onSelectNode(f.node_id, true)}
                >
                  <div className="list-row-main">
                    <span className="list-row-title">{f.path}</span>
                    <span className="list-row-sub">{f.line_count} lines · no static import edges</span>
                  </div>
                  <ChevronRight size={12} className="subtle" />
                </button>
              ))
            )}
          </div>
        </div>

        <div className="insight-card">
          <div className="insight-card-header">
            <span>Largest files by line count</span>
            <span className="pill">{insights.largest_files.length}</span>
          </div>
          <div className="insight-card-body">
            {insights.largest_files.map((f) => (
              <button
                key={f.node_id}
                type="button"
                className="list-row"
                onClick={() => onSelectNode(f.node_id, true)}
              >
                <span className="list-row-title">{f.path}</span>
                <span className="pill">{f.line_count} lines</span>
              </button>
            ))}
          </div>
        </div>

        {insights.parse_errors.length > 0 && (
          <div className="insight-card">
            <div className="insight-card-header">
              <span style={{ color: 'var(--danger)', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <AlertTriangle size={13} /> Syntax parse warnings
              </span>
              <span className="pill pill-danger">{insights.parse_errors.length}</span>
            </div>
            <div className="insight-card-body">
              {insights.parse_errors.map((err) => (
                <button
                  key={err.node_id}
                  type="button"
                  className="list-row"
                  onClick={() => onSelectNode(err.node_id, true)}
                >
                  <div className="list-row-main">
                    <span className="list-row-title">{err.path}</span>
                    <span className="list-row-sub" style={{ color: 'var(--danger)' }}>{err.error}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {insights.external_packages.length > 0 && (
          <div className="insight-card">
            <div className="insight-card-header">
              <span>External packages</span>
              <span className="pill">{insights.external_packages.length}</span>
            </div>
            <div className="insight-card-body">
              {insights.external_packages.map((pkg) => (
                <button
                  key={pkg.node_id}
                  type="button"
                  className="list-row"
                  onClick={() => onSelectNode(pkg.node_id, true)}
                >
                  <span className="list-row-title">{pkg.name}</span>
                  <span className="pill">{pkg.imported_by_count} files</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
