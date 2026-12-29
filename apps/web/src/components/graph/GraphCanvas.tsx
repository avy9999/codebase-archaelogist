import { useEffect, useMemo, useState } from 'react';
import {
  Background,
  BackgroundVariant,
  MarkerType,
  MiniMap,
  ReactFlow,
  useReactFlow,
  type Edge,
  type Node,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  Crosshair,
  Filter,
  Focus,
  Maximize2,
  RotateCcw,
  ZoomIn,
  ZoomOut,
  ArrowDown,
  ArrowRight,
} from 'lucide-react';
import { layoutWithDagre } from '../../lib/layout';
import type { GraphResponse, GraphViewMode, LayoutDirection } from '../../types/api';
import { nodeTypes, type CustomNodePayload } from './CustomNodes';

interface GraphCanvasProps {
  graph: GraphResponse | null;
  loading: boolean;
  viewMode: GraphViewMode;
  selectedNodeId: string | null;
  focusMode: boolean;
  includeExternal: boolean;
  directoryFilter: string;
  availableDirectories: string[];
  edgeTypeFilter: string[];
  impactDepth: number;
  layoutDirection: LayoutDirection;
  onSelectNode: (nodeId: string | null) => void;
  onChangeView: (view: GraphViewMode) => void;
  onToggleFocus: () => void;
  onToggleExternal: () => void;
  onChangeDirectory: (dir: string) => void;
  onChangeEdgeTypes: (types: string[]) => void;
  onChangeImpactDepth: (depth: number) => void;
  onChangeLayoutDirection: (dir: LayoutDirection) => void;
  onResetFilters: () => void;
}

const ALL_EDGE_TYPES = ['imports', 'contains', 'defines', 'calls', 'inherits'];

export function GraphCanvas({
  graph,
  loading,
  viewMode,
  selectedNodeId,
  focusMode,
  includeExternal,
  directoryFilter,
  availableDirectories,
  edgeTypeFilter,
  impactDepth,
  layoutDirection,
  onSelectNode,
  onChangeView,
  onToggleFocus,
  onToggleExternal,
  onChangeDirectory,
  onChangeEdgeTypes,
  onChangeImpactDepth,
  onChangeLayoutDirection,
  onResetFilters,
}: GraphCanvasProps) {
  const { fitView, zoomIn, zoomOut, setCenter, getNode } = useReactFlow();
  const [filtersOpen, setFiltersOpen] = useState(false);

  const neighborIds = useMemo(() => {
    const set = new Set<string>();
    if (!selectedNodeId || !graph) return set;
    set.add(selectedNodeId);
    for (const e of graph.edges) {
      if (e.source === selectedNodeId) set.add(e.target);
      if (e.target === selectedNodeId) set.add(e.source);
    }
    return set;
  }, [graph, selectedNodeId]);

  const { flowNodes, flowEdges } = useMemo(() => {
    if (!graph) {
      return { flowNodes: [] as Node<CustomNodePayload>[], flowEdges: [] as Edge[] };
    }

    const shouldDim = Boolean(selectedNodeId && (focusMode || neighborIds.size > 0));
    const rawEdges: Edge[] = graph.edges.map((e) => {
      const isConnected =
        Boolean(selectedNodeId) && (e.source === selectedNodeId || e.target === selectedNodeId);
      const isExternal = e.resolution_status === 'external';
      const stroke = isConnected
        ? 'var(--edge-active)'
        : isExternal
        ? 'var(--edge-external)'
        : 'var(--edge-default)';
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        type: 'smoothstep',
        animated: isConnected,
        label: viewMode === 'symbol' && e.relationship_type !== 'contains' ? e.relationship_type : undefined,
        labelStyle: { fill: 'var(--text-muted)', fontSize: 10, fontFamily: 'var(--font-mono)' },
        labelBgStyle: { fill: 'var(--bg-main)', fillOpacity: 0.9 },
        style: {
          stroke,
          strokeWidth: isConnected ? 1.8 : 1.15,
          strokeDasharray: isExternal || e.relationship_type === 'inherits' ? '4 3' : undefined,
          opacity: shouldDim ? (isConnected ? 1 : 0.16) : 0.85,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          width: 14,
          height: 14,
          color: stroke,
        },
      };
    });

    const rawNodes: Node<CustomNodePayload>[] = graph.nodes.map((n) => ({
      id: n.id,
      type: 'archaeologist',
      position: { x: 0, y: 0 },
      data: {
        node: n,
        isSelected: n.id === selectedNodeId,
        isDimmed: shouldDim && !neighborIds.has(n.id),
      },
    }));

    const laidOut = layoutWithDagre(rawNodes, rawEdges, layoutDirection);
    return { flowNodes: laidOut, flowEdges: rawEdges };
  }, [graph, selectedNodeId, focusMode, neighborIds, viewMode, layoutDirection]);

  // Fit viewport when graph view or layout changes
  useEffect(() => {
    if (flowNodes.length > 0) {
      const id = window.setTimeout(() => {
        void fitView({ padding: 0.16, duration: 240 });
      }, 60);
      return () => window.clearTimeout(id);
    }
  }, [viewMode, layoutDirection, graph?.meta.total_nodes, fitView]);

  const handleFocusSelected = () => {
    if (!selectedNodeId) return;
    const node = getNode(selectedNodeId);
    if (!node) return;
    void setCenter(node.position.x + 106, node.position.y + 38, { zoom: 1.15, duration: 280 });
  };

  const toggleEdgeType = (etype: string) => {
    if (edgeTypeFilter.includes(etype)) {
      onChangeEdgeTypes(edgeTypeFilter.filter((t) => t !== etype));
    } else {
      onChangeEdgeTypes([...edgeTypeFilter, etype]);
    }
  };

  return (
    <div style={{ flex: 1, position: 'relative', minHeight: 0, width: '100%' }}>
      {/* Floating Graph Toolbar */}
      <div className="graph-toolbar">
        <div className="toolbar-group">
          <select
            className="toolbar-select"
            aria-label="Graph view mode"
            value={viewMode}
            onChange={(e) => onChangeView(e.target.value as GraphViewMode)}
          >
            <option value="file">File graph</option>
            <option value="symbol">Symbol graph</option>
            <option value="directory">Directory tree</option>
            <option value="impact">Impact neighbourhood</option>
          </select>

          {viewMode === 'impact' && (
            <select
              className="toolbar-select"
              aria-label="Impact depth"
              value={impactDepth}
              onChange={(e) => onChangeImpactDepth(Number(e.target.value))}
            >
              <option value={1}>Depth 1</option>
              <option value={2}>Depth 2</option>
              <option value={3}>Depth 3</option>
            </select>
          )}

          <span className="toolbar-divider" />

          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => onChangeLayoutDirection(layoutDirection === 'TB' ? 'LR' : 'TB')}
            title={`Switch layout to ${layoutDirection === 'TB' ? 'left-to-right' : 'top-to-bottom'}`}
          >
            {layoutDirection === 'TB' ? <ArrowDown size={13} /> : <ArrowRight size={13} />}
            <span>{layoutDirection === 'TB' ? 'TB' : 'LR'}</span>
          </button>

          <button
            type="button"
            className={`btn btn-sm ${focusMode ? 'btn-primary' : 'btn-ghost'}`}
            onClick={onToggleFocus}
            title="Focus mode: dim unrelated nodes"
          >
            <Focus size={13} />
            <span>Focus</span>
          </button>
        </div>

        <div className="toolbar-group" style={{ position: 'relative' }}>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => setFiltersOpen((v) => !v)}
            aria-label="Graph filters"
          >
            <Filter size={13} />
            <span>Filters</span>
          </button>

          {filtersOpen && (
            <div className="graph-popover">
              <label style={{ display: 'flex', alignItems: 'center', gap: 7, fontSize: 12 }}>
                <input
                  type="checkbox"
                  checked={includeExternal}
                  onChange={onToggleExternal}
                />
                Show external packages
              </label>

              <div>
                <div className="field-label">Directory filter</div>
                <select
                  className="toolbar-select"
                  style={{ width: '100%' }}
                  value={directoryFilter}
                  onChange={(e) => onChangeDirectory(e.target.value)}
                >
                  <option value="">All directories</option>
                  {availableDirectories.map((dir) => (
                    <option key={dir} value={dir}>
                      {dir}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <div className="field-label">Edge types</div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                  {ALL_EDGE_TYPES.map((etype) => {
                    const active = edgeTypeFilter.length === 0 || edgeTypeFilter.includes(etype);
                    return (
                      <button
                        key={etype}
                        type="button"
                        className={`btn btn-sm ${active ? 'btn-primary' : ''}`}
                        onClick={() => toggleEdgeType(etype)}
                      >
                        {etype}
                      </button>
                    );
                  })}
                </div>
              </div>

              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  onResetFilters();
                  setFiltersOpen(false);
                }}
              >
                Reset filters
              </button>
            </div>
          )}

          <span className="toolbar-divider" />

          <button
            type="button"
            className="btn btn-ghost btn-icon"
            onClick={() => void zoomIn({ duration: 180 })}
            title="Zoom in"
            aria-label="Zoom in"
          >
            <ZoomIn size={14} />
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-icon"
            onClick={() => void zoomOut({ duration: 180 })}
            title="Zoom out"
            aria-label="Zoom out"
          >
            <ZoomOut size={14} />
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-icon"
            onClick={() => void fitView({ padding: 0.16, duration: 240 })}
            title="Fit graph to view"
            aria-label="Fit graph to view"
          >
            <Maximize2 size={14} />
          </button>
          {selectedNodeId && (
            <button
              type="button"
              className="btn btn-ghost btn-icon"
              onClick={handleFocusSelected}
              title="Center on selected node"
              aria-label="Center on selected node"
            >
              <Crosshair size={14} />
            </button>
          )}
          <button
            type="button"
            className="btn btn-ghost btn-icon"
            onClick={() => {
              onSelectNode(null);
              void fitView({ padding: 0.16, duration: 240 });
            }}
            title="Reset view"
            aria-label="Reset view"
          >
            <RotateCcw size={14} />
          </button>
        </div>
      </div>

      {/* Main Canvas */}
      <ReactFlow
        nodes={flowNodes}
        edges={flowEdges}
        nodeTypes={nodeTypes}
        fitView
        minZoom={0.12}
        maxZoom={2.5}
        nodesDraggable={true}
        nodesConnectable={false}
        onNodeClick={(_, node) => onSelectNode(node.id)}
        onPaneClick={() => onSelectNode(null)}
        proOptions={{ hideAttribution: true }}
      >
        <Background variant={BackgroundVariant.Dots} gap={18} size={1} color="var(--grid-dot)" />
        <MiniMap
          pannable
          zoomable
          nodeColor="var(--border-strong)"
          maskColor="rgba(17, 19, 19, 0.55)"
        />
      </ReactFlow>

      {/* Loading overlay */}
      {loading && (
        <div className="graph-filter-banner" style={{ top: 56, bottom: 'auto' }}>
          Loading graph…
        </div>
      )}

      {/* Filter / empty notice */}
      {graph && !loading && (graph.meta.filters_active || graph.meta.hidden_nodes_count > 0 || graph.meta.hidden_edges_count > 0) && (
        <div className="graph-filter-banner">
          <span>
            Showing {graph.meta.total_nodes} nodes, {graph.meta.total_edges} edges
            {graph.meta.hidden_nodes_count > 0 ? ` · ${graph.meta.hidden_nodes_count} hidden by filters` : ''}
          </span>
          <button type="button" className="btn btn-sm" onClick={onResetFilters}>
            Clear filters
          </button>
        </div>
      )}

      {graph && !loading && graph.nodes.length === 0 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            pointerEvents: 'none',
          }}
        >
          <div className="callout" style={{ pointerEvents: 'auto' }}>
            No nodes match the active view or filters.{' '}
            <button type="button" className="btn btn-sm" style={{ marginLeft: 8 }} onClick={onResetFilters}>
              Reset filters
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
