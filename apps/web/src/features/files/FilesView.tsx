import { useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  FileCode2,
  Folder,
  Play,
} from 'lucide-react';
import type { FilesResponse, FileTreeNode } from '../../types/api';

interface FilesViewProps {
  files: FilesResponse | null;
  loading: boolean;
  onSelectFile: (nodeId: string) => void;
  onOpenSource: (path: string) => void;
}

function TreeBranch({
  node,
  depth,
  onSelectFile,
  onOpenSource,
}: {
  node: FileTreeNode;
  depth: number;
  onSelectFile: (nodeId: string) => void;
  onOpenSource: (path: string) => void;
}) {
  const [expanded, setExpanded] = useState(depth < 2);

  if (node.node_type === 'directory') {
    return (
      <div>
        <button
          type="button"
          className="tree-row"
          style={{ paddingLeft: 8 + depth * 18 }}
          onClick={() => setExpanded((v) => !v)}
        >
          <span className="tree-row-left">
            {expanded ? <ChevronDown size={13} className="subtle" /> : <ChevronRight size={13} className="subtle" />}
            <Folder size={13} className="muted" />
            <span className="mono">{node.name}</span>
          </span>
          <span className="subtle mono" style={{ fontSize: 11 }}>{node.children.length}</span>
        </button>
        {expanded &&
          node.children.map((child) => (
            <TreeBranch
              key={child.id}
              node={child}
              depth={depth + 1}
              onSelectFile={onSelectFile}
              onOpenSource={onOpenSource}
            />
          ))}
      </div>
    );
  }

  return (
    <div className="tree-row" style={{ paddingLeft: 8 + depth * 18 }}>
      <button
        type="button"
        className="tree-row-left"
        style={{ background: 'transparent', border: 'none', padding: 0, flex: 1, textAlign: 'left' }}
        onClick={() => onSelectFile(node.id)}
      >
        <span style={{ width: 13 }} />
        <FileCode2 size={13} style={{ color: node.is_entry_point ? 'var(--accent)' : 'var(--text-secondary)' }} />
        <span className="mono">{node.name}</span>
        {node.is_entry_point && <Play size={10} style={{ color: 'var(--accent)' }} aria-label="Entry point" />}
        {node.parse_error && <AlertTriangle size={11} style={{ color: 'var(--danger)' }} aria-label="Syntax warning" />}
      </button>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <span className="subtle mono" style={{ fontSize: 11 }}>{node.language}</span>
        <span className="subtle mono" style={{ fontSize: 11 }}>{node.line_count ?? 0}L</span>
        <span className="subtle mono" style={{ fontSize: 11 }}>
          in {node.in_degree ?? 0} / out {node.out_degree ?? 0}
        </span>
        <button type="button" className="btn btn-sm" onClick={() => onOpenSource(node.path)}>
          Source
        </button>
      </div>
    </div>
  );
}

export function FilesView({ files, loading, onSelectFile, onOpenSource }: FilesViewProps) {
  if (loading) {
    return <div className="page-view muted">Loading file tree…</div>;
  }
  if (!files) {
    return <div className="page-view muted">No file index loaded.</div>;
  }

  return (
    <div className="page-view">
      <div className="page-header">
        <div>
          <h2 className="page-title">Repository Files</h2>
          <p className="page-subtitle">
            {files.total_files} indexed files across {files.directories.length} directories
          </p>
        </div>
      </div>

      <div className="tree-container">
        {files.tree.map((node) => (
          <TreeBranch
            key={node.id}
            node={node}
            depth={0}
            onSelectFile={onSelectFile}
            onOpenSource={onOpenSource}
          />
        ))}
      </div>
    </div>
  );
}
