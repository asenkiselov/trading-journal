import { useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { fileInput } from '@/lib/utils';
import { useSubmit } from '@/trades/useSubmit';
import { countsText } from './counts';
import type { FileLoaded } from './types';

/** A Flex report downloaded from IBKR, loaded as a sync would load it (SYNC-P1-001). */
export function LoadFile({ onLoaded }: { onLoaded: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  // a new input after each load, so the same file is not sent again by mistake
  const [picker, setPicker] = useState(0);
  const [result, setResult] = useState<string | null>(null);
  const { send, sending, error } = useSubmit();

  const load = () =>
    send(async () => {
      setResult(null);
      try {
        const loaded = await request<FileLoaded>('/api/sync/file', 'POST', file);
        const said = countsText(loaded.counts);
        setResult(
          said ? `Loaded: ${said}.` : 'Loaded: nothing new; the journal already had all of it.',
        );
        setFile(null);
        setPicker((n) => n + 1);
      } finally {
        // a refused file is a failed run too: the status and history are read again
        onLoaded();
      }
    });

  return (
    <Card data-testid="sync-file" className="space-y-2 p-4 text-sm">
      <h3 className="text-base font-semibold">Load a Flex file</h3>
      <p>
        If the IBKR service is not working, download the Flex report as XML from IBKR and load it
        here. It is read exactly as a sync reads it; loading the same file again changes nothing.
      </p>
      <label className="block">
        Flex report (.xml, up to 20 MB)
        <input
          key={picker}
          type="file"
          accept=".xml,text/xml,application/xml"
          data-testid="sync-file-input"
          className={fileInput}
          disabled={sending}
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null);
            setResult(null);
          }}
        />
      </label>
      <Button data-testid="sync-file-load" disabled={!file || sending} onClick={load}>
        {sending ? 'Loading…' : 'Load the file'}
      </Button>
      {error && (
        <p role="alert" data-testid="sync-file-error" className="text-destructive">
          {error}
        </p>
      )}
      {result && (
        <p role="status" data-testid="sync-file-result">
          {result}
        </p>
      )}
    </Card>
  );
}
