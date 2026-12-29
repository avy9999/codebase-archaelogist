import type { AnalysisJob, Repository } from '../../types/api';

interface StatusStripProps {
  repo: Repository | null;
  activeJob: AnalysisJob | null;
}

function formatTime(iso: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

export function StatusStrip({ repo, activeJob }: StatusStripProps) {
  const statusLabel = activeJob && activeJob.status === 'running'
    ? activeJob.stage.replace('_', ' ')
    : repo?.status ?? 'idle';

  const dotClass =
    statusLabel === 'ready' || statusLabel === 'complete'
      ? 'ok'
      : statusLabel === 'error' || statusLabel === 'failed'
      ? 'danger'
      : repo
      ? 'warn'
      : '';

  return (
    <footer className="status-strip">
      <div className="status-group">
        <span>
          <span className={`status-dot ${dotClass}`} />
          {statusLabel}
        </span>
        {repo && (
          <>
            <span>{repo.counts?.files ?? 0} files</span>
            <span>{repo.counts?.symbols ?? 0} symbols</span>
            <span>{repo.counts?.relationships ?? 0} relationships</span>
            {(repo.counts?.parse_errors ?? 0) > 0 && (
              <span style={{ color: 'var(--danger)' }}>
                {repo.counts.parse_errors} syntax warning{repo.counts.parse_errors === 1 ? '' : 's'}
              </span>
            )}
          </>
        )}
      </div>
      <div className="status-group status-hide-sm">
        <span>deterministic static analysis · no AI required</span>
        {repo && <span>indexed {formatTime(repo.last_analysed_at)}</span>}
      </div>
    </footer>
  );
}
