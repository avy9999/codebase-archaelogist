import { Handle, Position, type NodeProps } from '@xyflow/react';
import {
  AlertTriangle,
  Box,
  Braces,
  FileCode2,
  Folder,
  FolderGit2,
  Package,
  Play,
  SquareFunction,
} from 'lucide-react';
import type { GraphNodeData } from '../../types/api';

export interface CustomNodePayload extends Record<string, unknown> {
  node: GraphNodeData;
  isSelected: boolean;
  isDimmed: boolean;
}

function NodeIcon({ node }: { node: GraphNodeData }) {
  switch (node.node_type) {
    case 'repository':
      return <FolderGit2 size={13} />;
    case 'directory':
      return <Folder size={13} />;
    case 'class':
      return <Box size={13} />;
    case 'method':
      return <Braces size={13} />;
    case 'function':
      return <SquareFunction size={13} />;
    case 'external':
      return <Package size={13} />;
    default:
      return <FileCode2 size={13} />;
  }
}

export function ArchaeologistNode({ data, targetPosition, sourcePosition }: NodeProps) {
  const payload = data as CustomNodePayload;
  const { node, isSelected, isDimmed } = payload;

  const classes = ['graph-node'];
  if (isSelected) classes.push('selected');
  if (isDimmed) classes.push('dimmed');
  if (node.node_type === 'external') classes.push('external');
  if (node.node_type === 'directory' || node.node_type === 'repository') classes.push('directory');
  if (node.parse_error) classes.push('parse-error');
  else if (node.is_entry_point) classes.push('entry-point');

  const tag =
    node.node_type === 'file'
      ? node.language || 'file'
      : node.node_type;

  const showPath =
    node.path && node.path !== '.' && node.path !== node.label
      ? node.node_type === 'file'
        ? node.path
        : `${node.path}:${node.start_line ?? ''}`
      : node.node_type === 'external'
      ? 'third-party package'
      : null;

  return (
    <div className={classes.join(' ')}>
      <Handle type="target" position={targetPosition || Position.Top} />
      <div className="graph-node-header">
        <span style={{ color: node.is_entry_point ? 'var(--accent)' : 'var(--text-secondary)', display: 'inline-flex', flexShrink: 0 }}>
          <NodeIcon node={node} />
        </span>
        <span className="graph-node-title" title={node.qualified_name || node.path || node.label}>
          {node.label}
        </span>
        {node.is_entry_point && (
          <span title={node.entry_point_reason || 'Entry point'} style={{ marginLeft: 'auto', color: 'var(--accent)', display: 'inline-flex' }}>
            <Play size={10} />
          </span>
        )}
        {node.parse_error && (
          <span title={node.parse_error} style={{ marginLeft: 'auto', color: 'var(--danger)', display: 'inline-flex' }}>
            <AlertTriangle size={11} />
          </span>
        )}
      </div>

      {showPath && (
        <div className="graph-node-path" title={showPath}>
          {showPath}
        </div>
      )}

      <div className="graph-node-footer">
        <span className="graph-node-tag">{tag}</span>
        <span className="graph-node-degrees" title="Incoming / Outgoing relationships">
          <span>in {node.in_degree}</span>
          <span>out {node.out_degree}</span>
        </span>
      </div>
      <Handle type="source" position={sourcePosition || Position.Bottom} />
    </div>
  );
}

export const nodeTypes = {
  archaeologist: ArchaeologistNode,
};
