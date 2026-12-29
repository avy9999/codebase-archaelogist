export type WorkspaceTab = 'graph' | 'files' | 'symbols' | 'insights';
export type InspectorTab = 'overview' | 'details' | 'impact';
export type GraphViewMode = 'file' | 'symbol' | 'directory' | 'impact';
export type LayoutDirection = 'TB' | 'LR';

export interface LanguageStat {
  language: string;
  file_count: number;
  percentage: number;
}

export interface RepositoryCounts {
  files: number;
  python_files: number;
  symbols: number;
  relationships: number;
  external_packages: number;
  circular_groups: number;
  unresolved_imports: number;
  parse_errors: number;
}

export interface Repository {
  id: string;
  name: string;
  source_type: 'git' | 'zip' | 'fixture';
  source_url: string | null;
  branch: string | null;
  commit_hash: string | null;
  status: string;
  primary_languages: LanguageStat[];
  counts: RepositoryCounts;
  error_message: string | null;
  created_at: string;
  last_analysed_at: string | null;
  latest_job_id: string | null;
}

export type JobStage =
  | 'queued'
  | 'fetching'
  | 'scanning'
  | 'parsing'
  | 'resolving_imports'
  | 'building_graph'
  | 'complete'
  | 'failed';

export interface AnalysisJob {
  id: string;
  repository_id: string;
  status: 'queued' | 'running' | 'complete' | 'failed';
  stage: JobStage;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface ImportCreatedResponse {
  repository: Repository;
  job: AnalysisJob;
}

export interface GraphNodeData {
  id: string;
  node_type: 'repository' | 'directory' | 'file' | 'class' | 'function' | 'method' | 'external';
  label: string;
  path: string | null;
  qualified_name: string | null;
  language: string | null;
  file_type: string | null;
  line_count: number | null;
  start_line: number | null;
  end_line: number | null;
  parent_id: string | null;
  file_id: string | null;
  is_entry_point: boolean;
  entry_point_reason: string | null;
  parse_error: string | null;
  docstring_summary: string | null;
  in_degree: number;
  out_degree: number;
  symbol_count: number;
  metadata: Record<string, unknown>;
}

export interface GraphEdgeData {
  id: string;
  source: string;
  target: string;
  relationship_type: 'contains' | 'imports' | 'defines' | 'calls' | 'inherits';
  resolution_status: string;
  metadata: Record<string, unknown>;
}

export interface GraphResponse {
  view: GraphViewMode;
  nodes: GraphNodeData[];
  edges: GraphEdgeData[];
  meta: {
    total_nodes: number;
    total_edges: number;
    hidden_nodes_count: number;
    hidden_edges_count: number;
    filters_active: boolean;
  };
}

export interface FileTreeNode {
  id: string;
  name: string;
  path: string;
  node_type: 'directory' | 'file';
  language: string | null;
  file_type: string | null;
  line_count: number | null;
  symbol_count: number | null;
  in_degree: number | null;
  out_degree: number | null;
  is_entry_point: boolean;
  parse_error: string | null;
  children: FileTreeNode[];
}

export interface FilesResponse {
  repository_id: string;
  total_files: number;
  directories: string[];
  tree: FileTreeNode[];
}

export interface SymbolItem {
  id: string;
  name: string;
  qualified_name: string;
  kind: 'class' | 'function' | 'method';
  path: string;
  file_id: string;
  start_line: number;
  end_line: number;
  parent_id: string | null;
  is_async: boolean;
  docstring_summary: string | null;
}

export interface SymbolsResponse {
  repository_id: string;
  total: number;
  items: SymbolItem[];
}

export interface SearchResultItem {
  id: string;
  node_type: string;
  label: string;
  qualified_name: string | null;
  path: string | null;
  file_id: string | null;
  start_line: number | null;
  end_line: number | null;
  language: string | null;
  match_score: number;
}

export interface SearchResponse {
  query: string;
  total: number;
  results: SearchResultItem[];
}

export interface RelatedEdgeItem {
  edge_id: string;
  relationship_type: string;
  resolution_status: string;
  node_id: string;
  label: string;
  node_type: string;
  path: string | null;
  lines: number[];
}

export interface UnresolvedImport {
  source_file: string;
  source_node_id: string;
  module: string;
  imported_names: string[];
  line: number;
  raw_statement: string;
  reason: string;
}

export interface NodeDetailResponse {
  node: GraphNodeData;
  containing_file: GraphNodeData | null;
  breadcrumb: string[];
  symbols: GraphNodeData[];
  inbound: RelatedEdgeItem[];
  outbound: RelatedEdgeItem[];
  unresolved_imports: UnresolvedImport[];
}

export interface ImpactFileRef {
  node_id: string;
  label: string;
  path: string | null;
  node_type: string;
  language: string | null;
}

export interface NodeImpactResponse {
  node_id: string;
  scoped_to_file_id: string;
  scoped_to_path: string;
  direct_dependants: ImpactFileRef[];
  transitive_dependants: ImpactFileRef[];
  direct_dependencies: ImpactFileRef[];
  transitive_dependencies: ImpactFileRef[];
  external_dependencies: ImpactFileRef[];
  example_chains: string[][];
  disclaimer: string;
}

export interface RepositoryInsights {
  summary: {
    total_files: number;
    python_files: number;
    total_symbols: number;
    total_classes: number;
    total_functions: number;
    total_methods: number;
    total_relationships: number;
    internal_import_edges: number;
    external_packages_count: number;
    circular_groups_count: number;
    unresolved_imports_count: number;
    parse_errors_count: number;
  };
  most_imported_files: { node_id: string; path: string; label: string; language: string | null; count: number }[];
  highest_dependency_files: {
    node_id: string;
    path: string;
    label: string;
    language: string | null;
    internal_count: number;
    external_count: number;
    count: number;
  }[];
  isolated_files: { node_id: string; path: string; label: string; language: string | null; file_type: string | null; line_count: number }[];
  circular_import_groups: { size: number; files: { node_id: string; path: string; label: string }[] }[];
  unresolved_imports: UnresolvedImport[];
  largest_files: { node_id: string; path: string; label: string; language: string | null; line_count: number }[];
  entry_points: { node_id: string; path: string; label: string; reason: string }[];
  parse_errors: { node_id: string; path: string; error: string }[];
  external_packages: { node_id: string; name: string; imported_by_count: number }[];
  methodology_note: string;
}

export interface SourceViewResponse {
  path: string;
  language: string | null;
  line_count: number;
  truncated: boolean;
  content: string;
}
