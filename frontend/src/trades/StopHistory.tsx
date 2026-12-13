import { easternTime } from '@/easternTime';
import type { StopEvent } from '@/types';

const KINDS = { original: 'Original', move: 'Moved', correction: 'Correction' } as const;

export function StopHistory({ stops }: { stops: StopEvent[] }) {
  if (stops.length === 0) return null;
  return (
    <ol data-testid="stop-history" className="mt-2 space-y-1 text-sm">
      {stops.map((s) => (
        <li key={s.id}>
          <span className="font-medium">{KINDS[s.kind]}</span> {s.price},{' '}
          {easternTime(s.effectiveAt)}, by {s.author}
          {s.estimated && ' (estimated)'}
          {!s.confirmed && ' (to confirm)'}
          {s.reason && `: ${s.reason}`}
        </li>
      ))}
    </ol>
  );
}
