# Architecture

Codebase Archaeologist separates ingestion, discovery, parsing, relationship resolution,
graph construction, insights computation, persistence, and HTTP routing into independent modules.

```text
React + TypeScript + Vite (React Flow + dagre)
            │ HTTP / JSON
            ▼
FastAPI Router (`app/api/routes.py`)
            │
            ▼
Analysis Pipeline (`app/pipeline.py`)
  ├── 1. Ingestion (`app/ingestion/service.py`) — public HTTPS git clone / safe ZIP extract
  ├── 2. Discovery (`app/discovery/scanner.py`) — ignore rules, binary detection, language stats
  ├── 3. Parser (`app/parsers/python/parser.py`) — built-in Python `ast` (never executes code)
  ├── 4. Resolver (`app/resolution/resolver.py`) — internal, relative, stdlib, external, unresolved
  ├── 5. Graph Builder (`app/graph/builder.py`) — typed nodes/edges, stable IDs, NetworkX views
  └── 6. Insights (`app/insights/analyzer.py`) — SCC cycles, fan-in/out, isolated files, impact BFS
            │
            ▼
SQLite Storage (`app/storage/db.py`)
  ├── `repositories`
  ├── `analysis_jobs`
  ├── `file_nodes`, `symbols`, `edges`, `node_lookup`
  └── `graph_snapshots`
```

## Security model

- Repository code is treated strictly as data and is never executed.
- `validate_git_url` rejects local paths, non-HTTPS schemes, URL credentials, non-443 ports,
  private/loopback/link-local/reserved IPs, and hostnames resolving to restricted IP ranges.
- Git cloning runs with `core.hooksPath=/dev/null`, `core.symlinks=false`, `protocol.file.allow=never`,
  `http.followRedirects=false`, shallow depth, and timeouts.
- ZIP extraction rejects path traversal (`..`, absolute paths, drive letters), POSIX symlinks,
  excessive entry counts, and uncompressed sizes exceeding configured limits.
- Source viewer paths are checked against the workspace root and symlinks are denied.
- Absolute server paths are never returned in API responses.
