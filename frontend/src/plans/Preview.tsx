/** A plan's size and every limit it would break if it were entered now (PLAN-P0-004, 005). */
import { ruleOf } from '@/breaks/names';
import { money } from '@/money';
import type { Ban, PreviewItem } from './types';

const STATUS = {
  break: 'Would break',
  ok: 'Within the limit',
  cannot_evaluate: 'Not known',
  not_checked: 'No limit',
} as const;

export function Preview({
  shares,
  risk,
  position,
  target2r,
  target3r,
  sizeReason,
  items,
  ban,
}: {
  shares: number | null;
  risk: string | null;
  position: string | null;
  target2r: string | null;
  target3r: string | null;
  sizeReason: string | null;
  items: PreviewItem[];
  ban: Ban | null;
}) {
  // what has no limit says nothing; breaks first
  const shown = items
    .filter((item) => item.status !== 'not_checked')
    .sort((a, b) => Number(b.status === 'break') - Number(a.status === 'break'));
  return (
    <div data-testid="plan-preview" className="space-y-2 text-sm">
      <p>
        {shares === null ? 'No size' : `${shares} shares`}
        {risk !== null && `, risk ${money(risk)}`}
        {position !== null && `, position ${money(position)}`}
        {target2r !== null && ` · 2R ${money(target2r)}`}
        {target3r !== null && ` · 3R ${money(target3r)}`}
      </p>
      {sizeReason && <p className="text-muted-foreground">Why: {sizeReason}</p>}
      {ban && (
        <p role="alert" className="text-loss font-semibold">
          {ban.symbol} is banned from {ban.fromDate} to {ban.untilDate}: {ban.reason}
        </p>
      )}
      {shown.length > 0 && (
        <ul className="space-y-1">
          {shown.map((item) => (
            <li
              key={item.rule}
              data-testid="plan-preview-item"
              data-status={item.status}
              className={item.status === 'break' ? 'text-loss font-semibold' : undefined}
            >
              {item.status === 'break' ? ruleOf(item.rule).broken : ruleOf(item.rule).name}:{' '}
              {/* the answer in its colour: within in green, not known in amber */}
              <span
                className={
                  item.status === 'ok'
                    ? 'text-gain font-medium'
                    : item.status === 'cannot_evaluate'
                      ? 'text-open font-medium'
                      : undefined
                }
              >
                {STATUS[item.status]}
              </span>
              {item.limit !== null && ` (limit ${item.limit}, this ${item.actual ?? '—'})`}
              {item.missing.length > 0 && (
                <span className="text-muted-foreground">
                  {` — missing ${item.missing.join('; ')}`}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
