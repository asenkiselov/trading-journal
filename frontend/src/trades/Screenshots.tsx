import { useEffect, useRef, useState } from 'react';
import { messageOf, request } from '@/api';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Dialog } from '@/components/ui/dialog';
import type { Screenshot, TradeDetail } from '@/types';
import { useSubmit } from './useSubmit';

const TYPES = ['image/png', 'image/jpeg', 'image/webp'];
const MAX_BYTES = 10 * 1024 * 1024;

const source = (shot: Screenshot) => `/api/attachments/${encodeURIComponent(shot.id)}`;

interface Upload {
  key: number;
  name: string;
  error?: string;
}

/** Why a file cannot be sent; the server checks again. */
function refusal(file: File) {
  if (!TYPES.includes(file.type)) return 'Only PNG, JPEG and WebP images can be attached.';
  if (file.size > MAX_BYTES) return 'A screenshot can be at most 10 MB.';
}

export function Screenshots({
  trade,
  stale,
  reload,
}: {
  trade: TradeDetail;
  stale?: boolean;
  reload: () => Promise<boolean>;
}) {
  const [uploads, setUploads] = useState<Upload[]>([]);
  // by id: the list can change while a pop-up is open
  const [viewing, setViewing] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  // set when the page could not be refreshed, before the next waiting file is sent
  const blocked = useRef(false);
  // the same when something else on the page found it out of date
  const outOfDate = useRef(stale);
  useEffect(() => {
    outOfDate.current = stale;
  }, [stale]);
  const next = useRef(0);
  // one at a time, in the order chosen
  const queue = useRef(Promise.resolve());
  const editable = trade.status !== 'voided';
  const shots = trade.screenshots;
  const path = `/api/trades/${encodeURIComponent(trade.id)}/attachments`;

  function attach(files: File[], pasted = false) {
    // only possible while the page is up to date
    blocked.current = false;
    for (const file of files) {
      const key = ++next.current;
      const name = pasted ? 'Pasted image' : file.name;
      const error = refusal(file);
      setUploads((all) => [...all, { key, name, error }]);
      if (error) continue;
      queue.current = queue.current.then(async () => {
        const failed = (said: string) =>
          setUploads((all) => all.map((u) => (u.key === key ? { ...u, error: said } : u)));
        if (blocked.current || outOfDate.current)
          return failed('Not sent. Reload the page and add it again.');
        try {
          await request(path, 'POST', file);
          blocked.current = !(await reload());
          setUploads((all) => all.filter((u) => u.key !== key));
        } catch (problem) {
          failed(messageOf(problem));
        }
      });
    }
  }

  const paste = useRef<(event: ClipboardEvent) => void>(() => {});
  useEffect(() => {
    paste.current = (event) => {
      const data = event.clipboardData;
      const images = [...(data?.files ?? [])].filter((f) => f.type.startsWith('image/'));
      if (!images.length || !editable || stale || document.querySelector('[role=dialog]')) return;
      // copied cells and the like carry text and a picture of it: in a box the text is meant
      const inBox = (event.target as Element).closest?.('input, textarea');
      if (inBox && data?.types.includes('text/plain')) return;
      event.preventDefault();
      attach(images, true);
    };
  });
  useEffect(() => {
    const listen = (event: ClipboardEvent) => paste.current(event);
    document.addEventListener('paste', listen);
    return () => document.removeEventListener('paste', listen);
  }, []);

  if (!editable && !shots.length) return null;
  const name = (index: number) => `Screenshot ${index + 1} of ${trade.symbol}`;
  const at = (id: string | null) => shots.findIndex((shot) => shot.id === id);
  const viewed = at(viewing);
  const removed = at(removing);

  return (
    <Card className="space-y-3 p-4">
      <h3 className="text-base font-semibold">Screenshots</h3>
      {editable && (
        <div className="text-sm">
          <label htmlFor="screenshot-add" className="mb-1 block">
            Add images, or paste one from the clipboard (⌘V or Ctrl+V)
          </label>
          <input
            id="screenshot-add"
            type="file"
            multiple
            accept={TYPES.join(',')}
            data-testid="screenshot-add"
            className="file:bg-card file:text-card-foreground file:border-input file:mr-3 file:rounded-md file:border file:px-3 file:py-1.5"
            disabled={stale}
            onChange={(event) => {
              attach([...(event.target.files ?? [])]);
              event.target.value = '';
            }}
          />
        </div>
      )}
      {uploads.length > 0 && (
        <ul className="space-y-1 text-sm" aria-live="polite">
          {uploads.map((u) => (
            <li key={u.key}>
              {u.error ? (
                <span data-testid="screenshot-error" className="text-destructive">
                  {u.name}: {u.error}{' '}
                  <button
                    type="button"
                    data-testid="screenshot-dismiss"
                    className="underline"
                    onClick={() => setUploads((all) => all.filter((o) => o.key !== u.key))}
                  >
                    Dismiss
                  </button>
                </span>
              ) : (
                <span data-testid="screenshot-upload">Uploading {u.name}…</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {shots.length > 0 && (
        <ul className="flex flex-wrap gap-3">
          {shots.map((shot, index) => (
            <li key={shot.id} data-testid="screenshot-row" className="space-y-1">
              <button
                type="button"
                data-testid="screenshot-open"
                aria-label={`Open ${name(index)}`}
                className="block rounded-md border p-1"
                onClick={() => setViewing(shot.id)}
              >
                <img src={source(shot)} alt={name(index)} className="h-28 w-44 object-contain" />
              </button>
              {editable && (
                <Button
                  data-testid="screenshot-delete"
                  aria-label={`Remove ${name(index)}`}
                  disabled={stale}
                  onClick={() => setRemoving(shot.id)}
                >
                  Remove
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {viewed >= 0 && (
        <Dialog
          open
          wide
          title={name(viewed)}
          testId="screenshot-modal"
          onClose={() => setViewing(null)}
        >
          <img src={source(shots[viewed])} alt={name(viewed)} className="mx-auto max-w-full" />
          <div className="mt-3 flex justify-end">
            <Button
              variant="secondary"
              data-testid="screenshot-close"
              onClick={() => setViewing(null)}
            >
              Close
            </Button>
          </div>
        </Dialog>
      )}
      {removed >= 0 && (
        <RemoveDialog
          open
          name={name(removed)}
          onClose={() => setRemoving(null)}
          onSubmit={async () => {
            await request(source(shots[removed]), 'DELETE');
            await reload();
          }}
        />
      )}
    </Card>
  );
}

function RemoveDialog({
  open,
  name,
  onClose,
  onSubmit,
}: {
  open: boolean;
  name: string;
  onClose: () => void;
  onSubmit: () => Promise<void>;
}) {
  const { send, sending, error } = useSubmit();
  return (
    <Dialog
      open={open}
      title="Remove screenshot"
      testId="screenshot-delete-modal"
      onClose={() => !sending && onClose()}
    >
      <p className="mb-3 text-sm">
        {name} is removed and its file is deleted. This cannot be undone.
      </p>
      {error && (
        <p role="alert" data-testid="screenshot-delete-error" className="text-destructive text-sm">
          {error}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button
          variant="secondary"
          data-testid="screenshot-delete-cancel"
          disabled={sending}
          onClick={onClose}
        >
          Cancel
        </Button>
        <Button
          data-testid="screenshot-delete-save"
          disabled={sending}
          onClick={() =>
            send(async () => {
              await onSubmit();
              onClose();
            })
          }
        >
          Remove
        </Button>
      </div>
    </Dialog>
  );
}
