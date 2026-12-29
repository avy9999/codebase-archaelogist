import { useState, type FormEvent } from 'react';
import { FolderArchive, GitBranch, Sparkles, Upload, X } from 'lucide-react';
import { api } from '../../lib/api';
import type { ImportCreatedResponse } from '../../types/api';

interface ImportModalProps {
  onClose: () => void;
  onImported: (created: ImportCreatedResponse) => void;
}

type Mode = 'git' | 'zip';

export function ImportModal({ onClose, onImported }: ImportModalProps) {
  const [mode, setMode] = useState<Mode>('git');
  const [url, setUrl] = useState('');
  const [branch, setBranch] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === 'git') {
        if (!url.trim()) {
          throw new Error('Enter a public HTTPS Git repository URL.');
        }
        const created = await api.importGitUrl(url, branch);
        onImported(created);
      } else {
        if (!file) {
          throw new Error('Choose a .zip archive to upload.');
        }
        const created = await api.uploadZip(file);
        onImported(created);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Import failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleLoadFixture = async () => {
    setError(null);
    setSubmitting(true);
    try {
      const created = await api.importFixture('small_python_project');
      onImported(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load sample project.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <div style={{ fontWeight: 600, fontSize: 14 }}>Import Repository</div>
            <div className="subtle" style={{ fontSize: 11.5 }}>
              Source files are indexed statically and never executed.
            </div>
          </div>
          <button type="button" className="btn btn-icon" onClick={onClose} aria-label="Close import modal">
            <X size={15} />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="modal-body">
            <div style={{ display: 'flex', gap: 6 }}>
              <button
                type="button"
                className={`btn ${mode === 'git' ? 'btn-primary' : ''}`}
                style={{ flex: 1 }}
                onClick={() => {
                  setMode('git');
                  setError(null);
                }}
              >
                <GitBranch size={13} /> Public Git URL
              </button>
              <button
                type="button"
                className={`btn ${mode === 'zip' ? 'btn-primary' : ''}`}
                style={{ flex: 1 }}
                onClick={() => {
                  setMode('zip');
                  setError(null);
                }}
              >
                <FolderArchive size={13} /> Upload ZIP
              </button>
            </div>

            {mode === 'git' ? (
              <>
                <div>
                  <label className="field-label" htmlFor="git-url-input">
                    HTTPS Repository URL
                  </label>
                  <input
                    id="git-url-input"
                    type="text"
                    className="text-input mono"
                    placeholder="https://github.com/owner/repository.git"
                    value={url}
                    onChange={(e) => setUrl(e.target.value)}
                    autoFocus
                  />
                  <div className="subtle" style={{ fontSize: 11, marginTop: 4 }}>
                    Public HTTPS repositories only. Local paths, credentials, and private network addresses are rejected.
                  </div>
                </div>
                <div>
                  <label className="field-label" htmlFor="git-branch-input">
                    Branch (optional)
                  </label>
                  <input
                    id="git-branch-input"
                    type="text"
                    className="text-input mono"
                    placeholder="default branch"
                    value={branch}
                    onChange={(e) => setBranch(e.target.value)}
                  />
                </div>
              </>
            ) : (
              <div className="upload-zone">
                <Upload size={20} className="muted" />
                <div style={{ fontSize: 12.5 }}>
                  {file ? (
                    <span className="mono">{file.name} ({Math.max(1, Math.round(file.size / 1024))} KB)</span>
                  ) : (
                    'Select a ZIP archive containing your repository source files'
                  )}
                </div>
                <input
                  type="file"
                  accept=".zip,application/zip"
                  aria-label="ZIP archive file"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                />
                <div className="subtle" style={{ fontSize: 11 }}>
                  Limits: 25 MB archive, 100 MB uncompressed, 5,000 files. Path traversal and symlinks are blocked.
                </div>
              </div>
            )}

            {error && <div className="callout danger">{error}</div>}

            <div
              style={{
                borderTop: '1px solid var(--border)',
                paddingTop: 12,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 10,
              }}
            >
              <div className="subtle" style={{ fontSize: 11.5 }}>
                Want to test immediately offline?
              </div>
              <button
                type="button"
                className="btn btn-sm"
                disabled={submitting}
                onClick={handleLoadFixture}
              >
                <Sparkles size={12} />
                Load sample Python project
              </button>
            </div>
          </div>

          <div className="modal-footer">
            <button type="button" className="btn" onClick={onClose} disabled={submitting}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? 'Starting analysis…' : 'Start analysis'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
