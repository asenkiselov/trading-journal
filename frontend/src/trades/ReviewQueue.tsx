/** The needs-review queue: oldest first, next and previous without going back to the list
 * (TRD-P1-003, D10da-7). The order is kept for the session; a trade completed on the way stays in
 * place while it is open, and is gone from the queue once left. */
import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { reviewHref, tradesHref } from '@/routes';
import type { TradeSummary } from '@/types';
import { useLoad } from '@/useLoad';

const KEY = 'review-queue';
const WAITING = '/api/trades?status=needs-review';

type Listed = { items: TradeSummary[] };

// the list comes newest first; the queue goes oldest first
const oldestFirst = (data: Listed) => data.items.map((t) => t.id).reverse();

function saved(): string[] {
  try {
    const value = JSON.parse(sessionStorage.getItem(KEY) ?? '[]');
    return Array.isArray(value) ? value.filter((v) => typeof v === 'string') : [];
  } catch {
    return [];
  }
}

/** #/review: opens the oldest trade that needs review. */
export function ReviewStart() {
  const { data, error } = useLoad<Listed>(WAITING);
  const order = data ? oldestFirst(data) : null;
  const started = useRef(false);
  useEffect(() => {
    // once: the queue is saved and the first trade opened when the list arrives
    if (!data || started.current) return;
    const first = oldestFirst(data);
    if (!first.length) return;
    started.current = true;
    sessionStorage.setItem(KEY, JSON.stringify(first));
    location.replace(reviewHref(first[0]));
  }, [data]);
  if (error)
    return (
      <p role="alert" data-testid="review-queue-error" className="text-destructive">
        {error}
      </p>
    );
  if (order && order.length === 0)
    return (
      <p data-testid="review-queue-empty" className="text-muted-foreground">
        Nothing needs review.
      </p>
    );
  return <p data-testid="review-queue-loading">Loading…</p>;
}

/** Position, previous and next, above a trade opened from the queue. `changed` is the trade's
 * latest data: each change reads the queue again. */
export function ReviewQueue({ current, changed }: { current: string; changed: unknown }) {
  const { data, reload } = useLoad<Listed>(WAITING);
  const [order] = useState(saved);
  const first = useRef(true);
  useEffect(() => {
    // the first read is useLoad's own; after that, each change of the trade reads it again
    if (first.current) {
      first.current = false;
      return;
    }
    void reload();
  }, [changed, reload]);
  if (!data) return null;
  const waiting = new Set(data.items.map((t) => t.id));
  // trades that joined the queue since it started go at its end
  const known = [...order, ...oldestFirst(data).filter((id) => !order.includes(id))];
  const shown = known.filter((id) => waiting.has(id) || id === current);
  const at = shown.indexOf(current);
  const previous = at > 0 ? shown[at - 1] : null;
  const next = at >= 0 && at < shown.length - 1 ? shown[at + 1] : null;
  const go = (id: string | null) => {
    if (id) location.hash = reviewHref(id);
  };
  return (
    <nav aria-label="Needs-review queue" className="mb-3 flex flex-wrap items-center gap-2">
      <Button
        type="button"
        data-testid="review-queue-previous"
        disabled={!previous}
        onClick={() => go(previous)}
      >
        Previous
      </Button>
      <span data-testid="review-queue-position" className="text-sm">
        {at >= 0 ? `${at + 1} of ${shown.length}` : `${shown.length} waiting`}
      </span>
      <Button
        type="button"
        data-testid="review-queue-next"
        disabled={!next}
        onClick={() => go(next)}
      >
        Next
      </Button>
      {!next && (
        <span data-testid="review-queue-done" className="text-sm">
          {waiting.size === 0 || (waiting.size === 1 && waiting.has(current))
            ? 'Nothing else needs review. '
            : 'The end of the queue. '}
          <a href={tradesHref({ status: 'needs-review' })} className="underline">
            Back to the trades
          </a>
        </span>
      )}
    </nav>
  );
}
