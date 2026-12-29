import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { App } from '../App';
import { api } from '../lib/api';

vi.mock('../lib/api', () => ({
  api: {
    listRepositories: vi.fn(),
    getRepository: vi.fn(),
    importGitUrl: vi.fn(),
    uploadZip: vi.fn(),
    importFixture: vi.fn(),
    rerunAnalysis: vi.fn(),
    deleteRepository: vi.fn(),
    getJob: vi.fn(),
    getGraph: vi.fn(),
    getFiles: vi.fn(),
    getSymbols: vi.fn(),
    search: vi.fn(),
    getNodeDetail: vi.fn(),
    getNodeImpact: vi.fn(),
    getInsights: vi.fn(),
    getSource: vi.fn(),
  },
}));

const mockedApi = vi.mocked(api);

const sampleRepo = {
  id: 'repo1',
  name: 'small_python_project',
  source_type: 'fixture' as const,
  source_url: null,
  branch: 'fixture',
  commit_hash: null,
  status: 'ready',
  primary_languages: [{ language: 'python', file_count: 17, percentage: 94.4 }],
  counts: {
    files: 19,
    python_files: 17,
    symbols: 25,
    relationships: 40,
    external_packages: 2,
    circular_groups: 1,
    unresolved_imports: 1,
    parse_errors: 1,
  },
  error_message: null,
  created_at: '2026-12-29T12:00:00Z',
  last_analysed_at: '2026-12-29T12:00:05Z',
  latest_job_id: 'job1',
};

const sampleGraph = {
  view: 'file' as const,
  nodes: [
    {
      id: 'file_main',
      node_type: 'file' as const,
      label: 'main.py',
      path: 'app/main.py',
      qualified_name: null,
      language: 'python',
      file_type: 'source',
      line_count: 22,
      start_line: null,
      end_line: null,
      parent_id: 'dir_app',
      file_id: 'file_main',
      is_entry_point: true,
      entry_point_reason: 'Contains main guard',
      parse_error: null,
      docstring_summary: null,
      in_degree: 0,
      out_degree: 2,
      symbol_count: 1,
      metadata: {},
    },
    {
      id: 'file_cfg',
      node_type: 'file' as const,
      label: 'config.py',
      path: 'app/config.py',
      qualified_name: null,
      language: 'python',
      file_type: 'source',
      line_count: 18,
      start_line: null,
      end_line: null,
      parent_id: 'dir_app',
      file_id: 'file_cfg',
      is_entry_point: false,
      entry_point_reason: null,
      parse_error: null,
      docstring_summary: null,
      in_degree: 1,
      out_degree: 0,
      symbol_count: 2,
      metadata: {},
    },
  ],
  edges: [
    {
      id: 'edge_1',
      source: 'file_main',
      target: 'file_cfg',
      relationship_type: 'imports' as const,
      resolution_status: 'resolved_internal',
      metadata: { lines: [5] },
    },
  ],
  meta: {
    total_nodes: 2,
    total_edges: 1,
    hidden_nodes_count: 0,
    hidden_edges_count: 0,
    filters_active: false,
  },
};

const sampleInsights = {
  summary: {
    total_files: 19,
    python_files: 17,
    total_symbols: 25,
    total_classes: 7,
    total_functions: 9,
    total_methods: 9,
    total_relationships: 40,
    internal_import_edges: 14,
    external_packages_count: 2,
    circular_groups_count: 1,
    unresolved_imports_count: 1,
    parse_errors_count: 1,
  },
  most_imported_files: [{ node_id: 'file_cfg', path: 'app/config.py', label: 'config.py', language: 'python', count: 3 }],
  highest_dependency_files: [],
  isolated_files: [{ node_id: 'file_iso', path: 'app/utils/standalone.py', label: 'standalone.py', language: 'python', file_type: 'source', line_count: 2 }],
  circular_import_groups: [],
  unresolved_imports: [],
  largest_files: [{ node_id: 'file_main', path: 'app/main.py', label: 'main.py', language: 'python', line_count: 22 }],
  entry_points: [{ node_id: 'file_main', path: 'app/main.py', label: 'main.py', reason: 'Contains main guard' }],
  parse_errors: [],
  external_packages: [{ node_id: 'ext_fastapi', name: 'fastapi', imported_by_count: 1 }],
  methodology_note: 'All metrics are derived deterministically from static AST imports.',
};

beforeEach(() => {
  vi.resetAllMocks();
});

describe('Codebase Archaeologist UI', () => {
  it('renders clear empty state when no repositories are imported', async () => {
    mockedApi.listRepositories.mockResolvedValue([]);
    render(<App />);
    expect(await screen.findByText(/Understand the shape of a codebase/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Load sample project/i })).toBeInTheDocument();
  });

  it('loads graph, searches for a symbol, and displays node details in inspector', async () => {
    mockedApi.listRepositories.mockResolvedValue([sampleRepo]);
    mockedApi.getGraph.mockResolvedValue(sampleGraph);
    mockedApi.getFiles.mockResolvedValue({
      repository_id: 'repo1',
      total_files: 19,
      directories: ['app'],
      tree: [
        {
          id: 'file_main',
          name: 'main.py',
          path: 'app/main.py',
          node_type: 'file',
          language: 'python',
          file_type: 'source',
          line_count: 22,
          symbol_count: 1,
          in_degree: 0,
          out_degree: 2,
          is_entry_point: true,
          parse_error: null,
          children: [],
        },
      ],
    });
    mockedApi.getInsights.mockResolvedValue(sampleInsights);
    mockedApi.search.mockResolvedValue({
      query: 'config',
      total: 1,
      results: [
        {
          id: 'file_cfg',
          node_type: 'file',
          label: 'config.py',
          qualified_name: null,
          path: 'app/config.py',
          file_id: 'file_cfg',
          start_line: null,
          end_line: null,
          language: 'python',
          match_score: 85,
        },
      ],
    });
    mockedApi.getNodeDetail.mockResolvedValue({
      node: sampleGraph.nodes[1],
      containing_file: null,
      breadcrumb: ['app', 'config.py'],
      symbols: [],
      inbound: [
        {
          edge_id: 'edge_1',
          relationship_type: 'imports',
          resolution_status: 'resolved_internal',
          node_id: 'file_main',
          label: 'main.py',
          node_type: 'file',
          path: 'app/main.py',
          lines: [5],
        },
      ],
      outbound: [],
      unresolved_imports: [],
    });
    mockedApi.getNodeImpact.mockResolvedValue({
      node_id: 'file_cfg',
      scoped_to_file_id: 'file_cfg',
      scoped_to_path: 'app/config.py',
      direct_dependants: [
        { node_id: 'file_main', label: 'main.py', path: 'app/main.py', node_type: 'file', language: 'python' },
      ],
      transitive_dependants: [],
      direct_dependencies: [],
      transitive_dependencies: [],
      external_dependencies: [],
      example_chains: [],
      disclaimer: 'Static approximation based on resolvable import statements.',
    });

    const user = userEvent.setup();
    render(<App />);

    expect(await screen.findByText('main.py')).toBeInTheDocument();
    expect(screen.getByText(/19 files/i)).toBeInTheDocument();

    const searchInput = screen.getByPlaceholderText(/Search files, classes, functions/i);
    await user.type(searchInput, 'config');

    const resultBtn = await screen.findByRole('button', { name: /config\.py/i });
    await user.click(resultBtn);

    await waitFor(() => {
      expect(mockedApi.getNodeDetail).toHaveBeenCalledWith('file_cfg');
    });
    expect(await screen.findByText(/Inbound Dependents/i)).toBeInTheDocument();

    // Switch to Impact tab
    await user.click(screen.getByRole('tab', { name: 'Impact' }));
    expect(await screen.findByText(/Static approximation/i)).toBeInTheDocument();

    // Switch to Insights tab in top nav
    await user.click(screen.getByRole('button', { name: 'Insights' }));
    expect(await screen.findByText(/Highly depended-on files/i)).toBeInTheDocument();
  });

  it('shows clear error message on failed import', async () => {
    mockedApi.listRepositories.mockResolvedValue([]);
    mockedApi.importGitUrl.mockRejectedValue(new Error("Unsupported URL scheme 'file'. Only public HTTPS Git URLs are allowed."));
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole('button', { name: /Import Git URL/i }));
    const input = await screen.findByLabelText(/HTTPS Repository URL/i);
    await user.type(input, 'file:///etc/passwd');
    await user.click(screen.getByRole('button', { name: /Start analysis/i }));

    expect(await screen.findByText(/Unsupported URL scheme 'file'/i)).toBeInTheDocument();
  });
});
