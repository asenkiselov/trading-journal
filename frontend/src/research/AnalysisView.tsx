/** One analysis: its latest version, older ones on request, and its files. */
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useLoad } from '@/useLoad';
import { SafeMarkdown } from './SafeMarkdown';
import type { AnalysisFile, AnalysisDetail, AnalysisVersion } from './types';

const fileHref = (file: AnalysisFile) => `/api/analysis-files/${encodeURIComponent(file.id)}`;

export function Files({ files }: { files: AnalysisFile[] }) {
  if (!files.length) return null;
  return (
    <ul className="space-y-2" aria-label="Files">
      {files.map((file) => (
        <li key={file.id} data-testid="research-file">
          {file.contentType.startsWith('image/') ? (
            <img
              src={fileHref(file)}
              alt={file.name}
              loading="lazy"
              className="max-h-96 max-w-full rounded border"
            />
          ) : (
            <a href={fileHref(file)} download className="underline">
              Download {file.name} (PDF, {Math.ceil(file.size / 1024)} KB)
            </a>
          )}
        </li>
      ))}
    </ul>
  );
}

function Version({ version }: { version: AnalysisVersion }) {
  return (
    <div className="space-y-2" data-testid="research-version" data-number={version.number}>
      <p className="text-muted-foreground text-xs">
        Version {version.number} · {version.date} · {version.author}
        {version.verdict && ` · ${version.verdict}`}
      </p>
      <SafeMarkdown text={version.markdown} />
      <Files files={version.files} />
    </div>
  );
}

export function AnalysisView({ id }: { id: string }) {
  const { data, error } = useLoad<AnalysisDetail>(`/api/analyses/${encodeURIComponent(id)}`);
  const [number, setNumber] = useState<number | null>(null);
  if (error) {
    return (
      <p role="alert" data-testid="research-error" className="text-destructive">
        {error}
      </p>
    );
  }
  if (!data) return <p>Loading…</p>;
  const shown = data.versions.find((v) => v.number === number) ?? data.versions[0];
  return (
    <div className="space-y-3 rounded border p-3">
      {data.versions.length > 1 && (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Versions">
          {data.versions.map((v) => (
            <Button
              key={v.number}
              data-testid="research-version-pick"
              aria-pressed={v.number === shown.number}
              onClick={() => setNumber(v.number)}
            >
              Version {v.number}
              {v.number === data.versions[0].number && ' (latest)'}
            </Button>
          ))}
        </div>
      )}
      <Version version={shown} />
    </div>
  );
}
