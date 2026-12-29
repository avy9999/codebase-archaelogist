# API Reference

Base URL: `http://127.0.0.1:8000`

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Health check |
| `POST` | `/api/repositories/import-url` | Import and analyse a public HTTPS Git repository |
| `POST` | `/api/repositories/upload` | Upload and analyse a `.zip` archive |
| `POST` | `/api/repositories/import-fixture` | Load the bundled `small_python_project` fixture |
| `GET` | `/api/repositories` | List imported repositories |
| `GET` | `/api/repositories/{id}` | Repository metadata and counts |
| `DELETE` | `/api/repositories/{id}` | Delete repository metadata and extracted workspace |
| `POST` | `/api/repositories/{id}/analyse` | Re-run analysis on a repository |
| `GET` | `/api/jobs/{id}` | Actual job status and current pipeline stage |
| `GET` | `/api/repositories/{id}/graph` | Fetch filtered graph (`view=file\|symbol\|directory\|impact`) |
| `GET` | `/api/repositories/{id}/files` | Fetch hierarchical file tree |
| `GET` | `/api/repositories/{id}/symbols` | List/filter extracted symbols (`kind`, `q`, `limit`, `offset`) |
| `GET` | `/api/repositories/{id}/search?q=` | Search files and symbols |
| `GET` | `/api/nodes/{id}` | Node details, breadcrumb, symbols, inbound/outbound edges |
| `GET` | `/api/nodes/{id}/impact` | Direct and transitive dependants/dependencies |
| `GET` | `/api/repositories/{id}/insights` | Repository-level graph metrics and warnings |
| `GET` | `/api/repositories/{id}/source?path=` | Read-only source snapshot viewer |
