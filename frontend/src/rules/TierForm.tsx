import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { boxName, FIELDS, TIERS, type Typed } from './fields';
import type { Tier, TierName } from './types';

/** The limits of one tier. An empty box is a limit that is not set. */
export function TierForm({
  tier,
  values,
  fieldErrors,
  onChange,
}: {
  tier: TierName;
  values: Typed[TierName];
  fieldErrors: Record<string, string>;
  onChange: (field: keyof Tier, value: string) => void;
}) {
  return (
    <Card className="p-4">
      <fieldset className="space-y-3">
        <legend className="mb-2 font-semibold">{TIERS[tier]} tier</legend>
        {FIELDS.map(({ name, label, unit }) => {
          const box = boxName(tier, name);
          const wrong = fieldErrors[box];
          return (
            <div key={name}>
              <Label htmlFor={box}>{label}</Label>
              <Input
                id={box}
                data-testid={box}
                inputMode={unit === 'count' ? 'numeric' : 'decimal'}
                autoComplete="off"
                placeholder="no limit"
                value={values[name]}
                aria-invalid={wrong ? true : undefined}
                aria-describedby={wrong ? `${box}-error` : undefined}
                onChange={(event) => onChange(name, event.target.value)}
              />
              {wrong && (
                <p id={`${box}-error`} className="text-destructive mt-1 text-xs">
                  {wrong}
                </p>
              )}
            </div>
          );
        })}
      </fieldset>
    </Card>
  );
}
