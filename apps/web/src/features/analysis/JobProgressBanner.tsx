import { CheckCircle2, XCircle, Loader2 } from 'lucide-react';
import type { AnalysisJob, JobStage } from '../../types/api';

const ORDERED_STAGES: { id: JobStage; label: string }[] = [
  { id: 'fetching', label: 'Fetching' },
  { id: 'scanning', label: 'Scanning' },
  { id: 'parsing', label: 'Parsing' },
  { id: 'resolving_imports', label: 'Resolving imports' },
  { id: 'building_graph', label: 'Building graph' },
  { id: 'complete', label: 'Complete' },
];

interface JobProgressBannerProps {
  job: AnalysisJob;
  onDismiss?: () => void;
}

export function JobProgressBanner({ job, onDismiss }: JobProgressBannerProps) {
  const activeIdx = ORDERED_STAGES.findIndex((s) => s.id === job.stage);

  return (
    <div className="job-banner" role="status" aria-live="polite">
      <div className="stage-steps">
        {ORDERED_STAGES.map((stage, idx) => {
          let stateClass = '';
          if (job.status === 'failed') {
            if (idx === Math.max(0, activeIdx)) stateClass = 'failed';
          } else if (job.status === 'complete' || idx < activeIdx) {
            stateClass = 'done';
          } else if (idx === activeIdx || (job.stage === 'queued' && idx === 0)) {
            stateClass = 'active';
          }
          return (
            <span key={stage.id} className={`stage-step ${stateClass}`}>
              {stateClass === 'done' && <CheckCircle2 size={11} />}
              {stateClass === 'active' && <Loader2 size={11} className="spin" />}
              {stateClass === 'failed' && <XCircle size={11} />}
              {stage.label}
            </span>
          );
        })}
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        {job.status === 'failed' && (
          <span style={{ color: 'var(--danger)', fontSize: 12 }}>
            {job.error_message || 'Analysis failed.'}
          </span>
        )}
        {(job.status === 'complete' || job.status === 'failed') && onDismiss && (
          <button type="button" className="btn btn-sm" onClick={onDismiss}>
            Dismiss
          </button>
        )}
      </div>
    </div>
  );
}
