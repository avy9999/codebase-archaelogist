import { useEffect, useRef, useState } from 'react';
import { Copy, Check, X } from 'lucide-react';
import { api } from '../../lib/api';
import type { SourceViewResponse } from '../../types/api';

interface SourceViewerModalProps {
  repoId: string;
  path: string;
  startLine?: number | null;
  endLine?: number | null;
  onClose: () => void;
}

export function SourceViewerModal({
  repoId,
  path,
  startLine,
  endLine,
  onClose,
}: SourceViewerModalProps) {
  const [source, setSource] = useState<SourceViewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);
  const highlightRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getSource(repoId, path)
      .then((res) => {
        if (!cancelled) setSource(res);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [repoId, path]);

  useEffect(() => {
    if (source && highlightRef.current) {
      highlightRef.current.scrollIntoView({ block: 'center' });
    }
  }, [source]);

  const lines = source ? source.content.split(/\r?\n/) : [];
  const hlStart = startLine ?? -1;
  const hlEnd = endLine ?? hlStart;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card wide" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div style={{ minWidth: 0 }}>
            <div className="mono" style={{ fontSize: 12.5, fontWeight: 600 }}>
              {path}
            </div>
            <div className="subtle mono" style={{ fontSize: 11 }}>
              read-only source snapshot
              {startLine ? ` · highlighted L${startLine}–${endLine ?? startLine}` : ''}
              {source?.truncated ? ' · truncated at 512 KB' : ''}
            </div>
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                navigator.clipboard?.writeText(path).catch(() => {});
                setCopied(true);
                window.setTimeout(() => setCopied(false), 1200);
              }}
            >
              {copied ? <Check size={12} /> : <Copy size={12} />}
              {copied ? 'Copied' : 'Copy path'}
            </button>
            <button type="button" className="btn btn-icon" onClick={onClose} aria-label="Close source viewer">
              <X size={15} />
            </button>
          </div>
        </div>

        {loading ? (
          <div className="modal-body muted">Loading file contents…</div>
        ) : error ? (
          <div className="modal-body">
            <div className="callout danger">{error}</div>
          </div>
        ) : (
          <div className="source-code">
            {lines.map((line, idx) => {
              const num = idx + 1;
              const isHl = hlStart > 0 && num >= hlStart && num <= hlEnd;
              const attachRef = num === hlStart;
              return (
                <div
                  key={num}
                  ref={attachRef ? highlightRef : undefined}
                  className={`source-line ${isHl ? 'highlighted' : ''}`}
                >
                  <span className="source-line-num">{num}</span>
                  <span className="source-line-text">{line || ' '}</span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
