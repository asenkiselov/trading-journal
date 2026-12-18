import type { FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Select } from '@/components/ui/select';
import { shown } from '@/format';
import type { Setup as Entry, TradeDetail } from '@/types';
import { useLoad } from '@/useLoad';
import { useDraft } from './useDraft';

const storedIn = (trade: TradeDetail) => ({
  exitReasonId: trade.exitReasonId ?? '',
  mistakeTagIds: trade.mistakeTagIds,
  lesson: trade.lesson,
});

interface Props {
  trade: TradeDetail;
  stale?: boolean;
  onSaved: (trade: TradeDetail) => void;
}

/** What the user learnt. Every field is optional. */
export function ReviewPanel(props: Props) {
  if (props.trade.status !== 'voided') return <ReviewForm {...props} />;
  const { trade } = props;
  return (
    <Card data-testid="review-voided" className="p-4 text-sm">
      <h3 className="mb-1 text-base font-semibold">Review</h3>
      <p>Exit reason: {shown(trade.exitReason)}</p>
      <p>Mistakes: {shown(trade.mistakeTags.join(', '))}</p>
      {trade.lesson && <p className="whitespace-pre-wrap">Lesson: {trade.lesson}</p>}
    </Card>
  );
}

function ReviewForm({ trade, stale, onSaved }: Props) {
  const reasons = useLoad<{ items: Entry[] }>('/api/exit-reasons');
  const tags = useLoad<{ items: Entry[] }>('/api/mistake-tags');
  const stored = storedIn(trade);
  // something typed earlier may have been deleted from its list since
  const exists = (items: Entry[] | undefined, id: string, held: string[]) =>
    !items || held.includes(id) || items.some((e) => e.id === id);
  const { now, dirty, typed, change, save, sending, error } = useDraft(
    trade,
    `${trade.id}/review`,
    storedIn,
    onSaved,
    (values) => ({
      ...values,
      exitReasonId: exists(reasons.data?.items, values.exitReasonId, [stored.exitReasonId, ''])
        ? values.exitReasonId
        : stored.exitReasonId,
      mistakeTagIds: values.mistakeTagIds.filter((id) =>
        exists(tags.data?.items, id, stored.mistakeTagIds),
      ),
    }),
  );
  const busy = sending || stale;

  // a retired entry is offered only where it is already chosen or in a disagreement
  const offered = (items: Entry[] | undefined, held: string[]) =>
    (items ?? [])
      .filter((e) => !e.retired || held.includes(e.id))
      .map((e) => ({ id: e.id, name: e.retired ? `${e.name} (retired)` : e.name }));
  const reasonName = (id: string) =>
    reasons.data?.items.find((e) => e.id === id)?.name ?? 'another exit reason';
  const loadError = reasons.error ?? tags.error;

  function toggle(id: string, ticked: boolean) {
    const rest = now.mistakeTagIds.filter((other) => other !== id);
    typed({ mistakeTagIds: ticked ? [...rest, id] : rest });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    save();
  }

  return (
    <Card className="p-4">
      <form onSubmit={submit} className="space-y-4" aria-labelledby="review-heading">
        <h3 id="review-heading" className="text-base font-semibold">
          Review
        </h3>
        {trade.changedSinceReview && (
          <div data-testid="review-changed" className="text-sm">
            <p className="mb-1">The executions changed since you reviewed this trade.</p>
            <Button
              type="button"
              data-testid="review-confirm"
              disabled={busy}
              onClick={() => change({ reviewed: true })}
            >
              My review still holds
            </Button>
          </div>
        )}
        {loadError && (
          <p role="alert" data-testid="review-lists-error" className="text-destructive text-sm">
            The lists could not be loaded. {loadError}
          </p>
        )}
        <div>
          <Label htmlFor="review-exit-reason">Exit reason</Label>
          <Select
            id="review-exit-reason"
            data-testid="review-exit-reason"
            className="max-w-sm"
            value={now.exitReasonId}
            onChange={(event) => typed({ exitReasonId: event.target.value })}
          >
            <option value="">None</option>
            {offered(reasons.data?.items, [
              stored.exitReasonId,
              now.exitReasonId,
              ...(trade.conflict?.exitReasonId ?? []),
            ]).map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </Select>
          {trade.conflict?.exitReasonId && (
            <div data-testid="review-conflict-reason" className="mt-2 text-sm">
              <p>
                After a sync these disagree:{' '}
                {trade.conflict.exitReasonId.map(reasonName).join(', ')}.
              </p>
              <Button
                type="button"
                data-testid="review-keep-reason"
                disabled={busy}
                onClick={() => change({ exitReasonId: now.exitReasonId || null })}
              >
                Keep the reason shown above
              </Button>
            </div>
          )}
        </div>
        <fieldset>
          <legend className="text-sm font-medium">Mistakes</legend>
          <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
            {offered(tags.data?.items, [...stored.mistakeTagIds, ...now.mistakeTagIds]).map((e) => (
              <label key={e.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  data-testid="review-tag"
                  data-id={e.id}
                  checked={now.mistakeTagIds.includes(e.id)}
                  onChange={(event) => toggle(e.id, event.target.checked)}
                />
                {e.name}
              </label>
            ))}
          </div>
        </fieldset>
        <div>
          <Label htmlFor="review-lesson">Lesson</Label>
          <textarea
            id="review-lesson"
            data-testid="review-lesson"
            rows={4}
            maxLength={10000}
            className="bg-card text-card-foreground border-input w-full rounded-md border px-3 py-2"
            value={now.lesson}
            onChange={(event) => typed({ lesson: event.target.value })}
          />
          {trade.conflict?.lesson && (
            <div data-testid="review-conflict-lesson" className="mt-2 text-sm">
              <p>After a sync these lessons disagree:</p>
              <ul className="list-disc pl-5">
                {trade.conflict.lesson.map((lesson) => (
                  <li key={lesson} className="whitespace-pre-wrap">
                    {lesson}
                  </li>
                ))}
              </ul>
              <Button
                type="button"
                data-testid="review-keep-lesson"
                disabled={busy}
                onClick={() => change({ lesson: now.lesson })}
              >
                Keep the lesson in the box
              </Button>
            </div>
          )}
        </div>
        {error && (
          <p role="alert" data-testid="review-error" className="text-destructive text-sm">
            {error}
          </p>
        )}
        <Button type="submit" data-testid="review-save" disabled={busy}>
          Save review
        </Button>
        {dirty && (
          <span data-testid="review-unsaved" className="text-muted-foreground ml-3 text-sm">
            Not saved yet
          </span>
        )}
      </form>
    </Card>
  );
}
