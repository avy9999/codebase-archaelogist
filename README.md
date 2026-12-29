# Codebase Archaeologist

**Understand the shape of a codebase before you start changing it.**

Codebase Archaeologist turns an unfamiliar Python repository into an explorable map of its files,
AST symbols, import dependencies, circular import groups, and static impact chains — **using
deterministic code analysis with no AI API key required**.

## Features (MVP)

- **Repository ingestion:** Public HTTPS Git URL cloning or safe `.zip` archive upload, plus a
  built-in `small_python_project` fixture for immediate offline demos.
- **Deterministic Python AST parser:** Extracts classes, functions, async functions, methods,
  line ranges, docstrings, absolute/relative imports, class inheritance, conservative direct calls,
  and candidate entry points without ever executing repository code.
- **Explicit unresolved imports:** Internal modules that cannot be resolved are surfaced explicitly
  rather than guessed or invented.
- **Graceful syntax handling:** Files with syntax errors record a warning without aborting analysis.
- **Interactive graph views:** File graph (default), Symbol graph, Directory tree, and Impact
  neighbourhood using React Flow + dagre with focus mode, zoom/fit/reset, layout switching (`TB`/`LR`),
  external package toggle, directory filter, and edge-type filters.
- **Inspector & source viewer:** Search files and symbols, inspect inbound/outbound relationships,
  navigate from symbols to their containing file, copy paths, expand a file's symbols, and view
  highlighted line ranges in a read-only source snapshot modal.
- **Insights & static impact analysis:** Most depended-on files, highest outbound dependencies,
  isolated Python files, circular import groups (SCC), unresolved internal imports, largest files,
  direct & transitive dependants/dependencies with shortest example chains.
- **Technical field notebook UI:** Restrained dark charcoal theme by default (plus optional light
  theme toggle) using CSS variables and responsive drawer layout on smaller screens.

## Security Safeguards

- Imported repository files are never executed.
- Strict HTTPS URL validation (blocks local paths, non-HTTPS schemes, credentials, private/loopback/link-local IPs).
- Safe ZIP extraction (blocks path traversal, POSIX symlinks, zip bombs, and oversized uploads).
- Rate limiting on import and analysis endpoints.
- Source viewer blocks path traversal and symlinks; absolute server paths are never returned in API responses.

## Project Structure

```text
├── apps/
│   ├── api/                 # FastAPI backend, AST parser, resolver, NetworkX graph, SQLite
│   └── web/                 # React + TypeScript + Vite + React Flow frontend
├── fixtures/
│   ├── small_python_project/
│   └── expected_results/
├── docs/
│   ├── architecture.md
│   └── api.md
└── docker-compose.yml
```

## Local Setup

### 1. Start the Backend API

```powershell
cd apps\api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 2. Start the Frontend Web App

```powershell
cd apps\web
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` requests to `http://127.0.0.1:8000`.

### 3. Demo Workflow

1. Click **Load sample project** (or upload a ZIP / paste a public HTTPS Python Git URL).
2. Watch real pipeline stages advance: `fetching → scanning → parsing → resolving_imports → building_graph → complete`.
3. Search for `place_order` or `OrderService`, select it, and inspect its containing file (`app/services/order_service.py`).
4. Open the **Impact** tab to view direct and transitive dependants (`app/api/routes.py`, `app/main.py`).
5. Click **View source** to jump straight to the highlighted line range.
6. Switch to **Insights** to see circular import group (`auth.py ↔ billing.py`), unresolved import (`legacy_tax`), isolated file (`standalone.py`), and syntax warning (`broken_syntax.py`).

## Running Tests

Backend (Pytest):
```powershell
apps\api\.venv\Scripts\pytest.exe apps\api -v
```

Frontend (Vitest + TypeScript build):
```powershell
npm --prefix apps\web run build
npm --prefix apps\web run test
```

## Known Limitations

- Deep AST extraction currently targets **Python** only; other files are still indexed in the file tree.
- Dynamic imports (`importlib`, `exec`, runtime plugin loading) cannot be resolved statically.
- Import edges indicate static import statements, not guaranteed runtime execution.
- Impact analysis is a static approximation and does not guarantee breakage.
