import { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import type { AnalysisJob } from '../types/api';

export function useJobPolling(
  jobId: string | null,
  onComplete: (job: AnalysisJob) => void,
  onFail?: (job: AnalysisJob) => void
): AnalysisJob | null {
  const [job, setJob] = useState<AnalysisJob | null>(null);
  const onCompleteRef = useRef(onComplete);
  const onFailRef = useRef(onFail);
  onCompleteRef.current = onComplete;
  onFailRef.current = onFail;

  useEffect(() => {
    if (!jobId) {
      setJob(null);
      return;
    }

    let cancelled = false;
    let timer: number | undefined;

    const poll = async () => {
      try {
        const next = await api.getJob(jobId);
        if (cancelled) return;
        setJob(next);
        if (next.status === 'complete') {
          onCompleteRef.current(next);
          return;
        }
        if (next.status === 'failed') {
          onFailRef.current?.(next);
          return;
        }
        timer = window.setTimeout(poll, 450);
      } catch {
        if (!cancelled) {
          timer = window.setTimeout(poll, 900);
        }
      }
    };

    void poll();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [jobId]);

  return job;
}
