import type {
  AnalysisJob,
  FilesResponse,
  GraphResponse,
  GraphViewMode,
  ImportCreatedResponse,
  NodeDetailResponse,
  NodeImpactResponse,
  Repository,
  RepositoryInsights,
  SearchResponse,
  SourceViewResponse,
  SymbolsResponse,
} from '../types/api';

const RAW_API_ORIGIN = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');
const API_BASE = RAW_API_ORIGIN ? `${RAW_API_ORIGIN}/api` : '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data && typeof data.detail === 'string') {
        message = data.detail;
      }
    } catch {
      // keep default message
    }
    throw new Error(message);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  listRepositories(): Promise<Repository[]> {
    return request<Repository[]>('/repositories');
  },
  getRepository(repoId: string): Promise<Repository> {
    return request<Repository>(`/repositories/${encodeURIComponent(repoId)}`);
  },
  importGitUrl(url: string, branch?: string, name?: string): Promise<ImportCreatedResponse> {
    return request<ImportCreatedResponse>('/repositories/import-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        url: url.trim(),
        branch: branch?.trim() || undefined,
        name: name?.trim() || undefined,
      }),
    });
  },
  uploadZip(file: File): Promise<ImportCreatedResponse> {
    const form = new FormData();
    form.append('file', file);
    return request<ImportCreatedResponse>('/repositories/upload', {
      method: 'POST',
      body: form,
    });
  },
  importFixture(fixtureId: 'small_python_project' = 'small_python_project'): Promise<ImportCreatedResponse> {
    return request<ImportCreatedResponse>('/repositories/import-fixture', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fixture_id: fixtureId }),
    });
  },
  rerunAnalysis(repoId: string): Promise<AnalysisJob> {
    return request<AnalysisJob>(`/repositories/${encodeURIComponent(repoId)}/analyse`, {
      method: 'POST',
    });
  },
  deleteRepository(repoId: string): Promise<void> {
    return request<void>(`/repositories/${encodeURIComponent(repoId)}`, {
      method: 'DELETE',
    });
  },
  getJob(jobId: string): Promise<AnalysisJob> {
    return request<AnalysisJob>(`/jobs/${encodeURIComponent(jobId)}`);
  },
  getGraph(
    repoId: string,
    params: {
      view: GraphViewMode;
      nodeId?: string | null;
      includeExternal?: boolean;
      edgeTypes?: string[];
      nodeTypes?: string[];
      directory?: string;
      depth?: number;
      expandFiles?: string[];
    }
  ): Promise<GraphResponse> {
    const qs = new URLSearchParams();
    qs.set('view', params.view);
    if (params.nodeId) qs.set('node_id', params.nodeId);
    qs.set('include_external', String(params.includeExternal ?? true));
    if (params.edgeTypes && params.edgeTypes.length > 0) qs.set('edge_types', params.edgeTypes.join(','));
    if (params.nodeTypes && params.nodeTypes.length > 0) qs.set('node_types', params.nodeTypes.join(','));
    if (params.directory) qs.set('directory', params.directory);
    if (params.depth) qs.set('depth', String(params.depth));
    if (params.expandFiles && params.expandFiles.length > 0) qs.set('expand_files', params.expandFiles.join(','));
    return request<GraphResponse>(`/repositories/${encodeURIComponent(repoId)}/graph?${qs.toString()}`);
  },
  getFiles(repoId: string): Promise<FilesResponse> {
    return request<FilesResponse>(`/repositories/${encodeURIComponent(repoId)}/files`);
  },
  getSymbols(repoId: string, params?: { kind?: string; q?: string }): Promise<SymbolsResponse> {
    const qs = new URLSearchParams();
    if (params?.kind) qs.set('kind', params.kind);
    if (params?.q) qs.set('q', params.q);
    return request<SymbolsResponse>(`/repositories/${encodeURIComponent(repoId)}/symbols?${qs.toString()}`);
  },
  search(repoId: string, q: string): Promise<SearchResponse> {
    const qs = new URLSearchParams({ q });
    return request<SearchResponse>(`/repositories/${encodeURIComponent(repoId)}/search?${qs.toString()}`);
  },
  getNodeDetail(nodeId: string): Promise<NodeDetailResponse> {
    return request<NodeDetailResponse>(`/nodes/${encodeURIComponent(nodeId)}`);
  },
  getNodeImpact(nodeId: string): Promise<NodeImpactResponse> {
    return request<NodeImpactResponse>(`/nodes/${encodeURIComponent(nodeId)}/impact`);
  },
  getInsights(repoId: string): Promise<RepositoryInsights> {
    return request<RepositoryInsights>(`/repositories/${encodeURIComponent(repoId)}/insights`);
  },
  getSource(repoId: string, path: string): Promise<SourceViewResponse> {
    const qs = new URLSearchParams({ path });
    return request<SourceViewResponse>(`/repositories/${encodeURIComponent(repoId)}/source?${qs.toString()}`);
  },
};
