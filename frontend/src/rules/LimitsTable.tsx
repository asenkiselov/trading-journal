import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';
import { boxName, FIELDS, TIER_NAMES, TIERS, type Typed } from './fields';
import type { Tier, TierName } from './types';

/** Every limit on its own row with the two tiers side by side, so they can be compared. An empty
 * box is a limit that is not set. */
export function LimitsTable({
  typed,
  active,
  fieldErrors,
  onChange,
}: {
  typed: Typed;
  active: TierName | null;
  fieldErrors: Record<string, string>;
  onChange: (tier: TierName, field: keyof Tier, value: string) => void;
}) {
  return (
    <div className="bg-card max-w-4xl overflow-x-auto rounded-md border">
      <table aria-label="Limits by tier" className="w-full text-sm">
        <thead>
          <tr className="border-b">
            <th scope="col" className="text-muted-foreground px-4 py-2 text-left font-medium">
              Limit
            </th>
            {TIER_NAMES.map((tier) => (
              <th
                key={tier}
                id={`limits-head-${tier}`}
                scope="col"
                className={cn(
                  'w-40 px-3 py-2 text-left font-medium sm:w-48',
                  tier === active
                    ? 'text-foreground border-accent border-b-2'
                    : 'text-muted-foreground',
                )}
              >
                {TIERS[tier]} tier{tier === active && ', active'}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {FIELDS.map(({ name, label, unit }) => (
            <tr key={name} className="border-b last:border-0">
              <th scope="row" id={`limits-row-${name}`} className="px-4 py-2 text-left font-normal">
                {label}
              </th>
              {TIER_NAMES.map((tier) => {
                const box = boxName(tier, name);
                const wrong = fieldErrors[box];
                return (
                  <td
                    key={tier}
                    className={cn('px-3 py-1.5 align-top', tier === active && 'bg-background')}
                  >
                    <Input
                      id={box}
                      data-testid={box}
                      aria-label={`${label}, ${TIERS[tier]} tier`}
                      inputMode={unit === 'count' ? 'numeric' : 'decimal'}
                      autoComplete="off"
                      placeholder="no limit"
                      value={typed[tier][name]}
                      aria-invalid={wrong ? true : undefined}
                      aria-describedby={wrong ? `${box}-error` : undefined}
                      onChange={(event) => onChange(tier, name, event.target.value)}
                      className="text-right"
                    />
                    {wrong && (
                      <p id={`${box}-error`} className="text-destructive mt-1 text-xs">
                        {wrong}
                      </p>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
