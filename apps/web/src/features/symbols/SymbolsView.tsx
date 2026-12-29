import { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { useDebounce } from '../../hooks/useDebounce';
import { api } from '../../lib/api';
import type { SymbolItem } from '../../types/api';

interface SymbolsViewProps {
  repoId: string;
  onSelectSymbol: (symbolId: string) => void;
  onOpenSource: (path: string, startLine: number, endLine: number) => void;
}

export function SymbolsView({ repoId, onSelectSymbol, onOpenSource }: SymbolsViewProps) {
  const [kind, setKind] = useState<string>('');
  const [query, setQuery] = useState('');
  const debouncedQuery = useDebounce(query, 180);
  const [items, setItems] = useState<SymbolItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .getSymbols(repoId, { kind: kind || undefined, q: debouncedQuery || undefined })
      .then((res) => {
        if (!cancelled) {
          setItems(res.items);
          setTotal(res.total);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [repoId, kind, debouncedQuery]);

  return (
    <div className="page-view">
      <div className="page-header">
        <div>
          <h2 className="page-title">Extracted Symbols</h2>
          <p className="page-subtitle">
            {total} classes, structs, interfaces, functions, and methods extracted deterministically
          </p>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <div className="search-box" style={{ width: 240 }}>
            <Search size={13} />
            <input
              type="text"
              className="search-input"
              placeholder="Filter symbols…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <select
            className="toolbar-select"
            aria-label="Filter symbol kind"
            value={kind}
            onChange={(e) => setKind(e.target.value)}
          >
            <option value="">All kinds</option>
            <option value="class">Classes</option>
            <option value="function">Functions</option>
            <option value="method">Methods</option>
          </select>
        </div>
      </div>

      {loading ? (
        <div className="muted">Loading symbols…</div>
      ) : items.length === 0 ? (
        <div className="callout">No symbols match the current filter.</div>
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>Symbol</th>
              <th>Kind</th>
              <th>Location</th>
              <th>Lines</th>
              <th style={{ textAlign: 'right' }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.map((sym) => (
              <tr key={sym.id}>
                <td>
                  <div className="mono" style={{ fontWeight: 500 }}>{sym.name}</div>
                  <div className="mono subtle" style={{ fontSize: 11 }}>{sym.qualified_name}</div>
                </td>
                <td>
                  <span className="pill">{sym.is_async ? `async ${sym.kind}` : sym.kind}</span>
                </td>
                <td className="mono muted">{sym.path}</td>
                <td className="mono subtle">L{sym.start_line}–{sym.end_line}</td>
                <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                  <button
                    type="button"
                    className="btn btn-sm"
                    style={{ marginRight: 6 }}
                    onClick={() => onSelectSymbol(sym.id)}
                  >
                    Inspect
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => onOpenSource(sym.path, sym.start_line, sym.end_line)}
                  >
                    Source
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
