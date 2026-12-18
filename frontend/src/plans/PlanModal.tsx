/** Enter or change a plan. Shares, risk and times are the app's to set (PLAN-P0-003, 004). */
import { type FormEvent, useEffect, useState } from 'react';
import { api } from '@/api';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select } from '@/components/ui/select';
import type { Setup } from '@/types';
import { Preview } from './Preview';
import { planBody, type PlanValues, type Sizing, VERDICT_NAMES } from './types';

const WAIT_MS = 300;

/** Sizing is a question, not a change, so it does not tell the screens to reload. */
async function sizeOf(values: PlanValues): Promise<Sizing> {
  const response = await api('/api/plans/size', 'POST', planBody(values));
  const body = await response.json().catch(() => null);
  if (!response.ok)
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'Check the values.');
  return body as Sizing;
}

export function PlanModal({
  open,
  onClose,
  onSubmit,
  start,
  editing,
  sending,
  error,
  fieldErrors,
  setups,
}: {
  open: boolean;
  onClose: () => void;
  onSubmit: (values: PlanValues) => void;
  start: PlanValues;
  editing: boolean;
  sending: boolean;
  error: string | null;
  fieldErrors: Record<string, string>;
  setups: Setup[];
}) {
  const [values, setValues] = useState(start);
  const [sizing, setSizing] = useState<Sizing | null>(null);
  const [sizeError, setSizeError] = useState<string | null>(null);

  useEffect(() => {
    if (!values.symbol.trim() || !values.entry.trim() || !values.stop.trim()) {
      setSizing(null);
      setSizeError(null);
      return;
    }
    let current = true;
    const timer = setTimeout(() => {
      sizeOf(values).then(
        (found) => {
          if (!current) return;
          setSizing(found);
          setSizeError(null);
        },
        (problem: Error) => {
          if (!current) return;
          setSizing(null);
          setSizeError(problem.message);
        },
      );
    }, WAIT_MS);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [values]);

  const field = (name: keyof PlanValues) => ({
    id: `plan-${name}`,
    'data-testid': `plan-${name}`,
    value: values[name],
    'aria-invalid': fieldErrors[name] ? true : undefined,
    'aria-describedby': fieldErrors[name] ? `plan-${name}-error` : undefined,
    onChange: (event: { target: { value: string } }) =>
      setValues({ ...values, [name]: event.target.value }),
  });
  const problem = (name: string) =>
    fieldErrors[name] && (
      <p id={`plan-${name}-error`} data-testid={`plan-${name}-error`} className="text-destructive">
        {fieldErrors[name]}
      </p>
    );

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(values);
  }

  return (
    <Dialog
      open={open}
      title={editing ? 'Change the plan' : 'New plan'}
      testId="plan-modal"
      onClose={onClose}
    >
      <form className="space-y-3 text-sm" onSubmit={submit}>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <Label htmlFor="plan-symbol">Ticker</Label>
            <Input required maxLength={40} disabled={editing} {...field('symbol')} />
            {problem('symbol')}
          </div>
          <div>
            <Label htmlFor="plan-direction">Direction</Label>
            <Select disabled={editing} {...field('direction')}>
              <option value="long">long</option>
              <option value="short">short</option>
            </Select>
          </div>
          <div>
            <Label htmlFor="plan-broker">Broker (blank: your only one)</Label>
            <Input maxLength={20} disabled={editing} {...field('broker')} />
          </div>
          <div>
            <Label htmlFor="plan-account">Account (blank: your only one)</Label>
            <Input maxLength={32} disabled={editing} {...field('account')} />
            {problem('account')}
          </div>
          <div>
            <Label htmlFor="plan-entry">Entry</Label>
            <Input required inputMode="decimal" {...field('entry')} />
            {problem('entry')}
          </div>
          <div>
            <Label htmlFor="plan-stop">Stop</Label>
            <Input required inputMode="decimal" {...field('stop')} />
            {problem('stop')}
          </div>
          <div>
            <Label htmlFor="plan-setupId">Setup</Label>
            <Select {...field('setupId')}>
              <option value="">None</option>
              {setups
                .filter((s) => !s.retired || s.id === start.setupId)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
            </Select>
          </div>
          <div>
            <Label htmlFor="plan-verdict">Verdict</Label>
            <Select {...field('verdict')}>
              {Object.entries(VERDICT_NAMES).map(([value, name]) => (
                <option key={value} value={value}>
                  {name}
                </option>
              ))}
            </Select>
          </div>
        </div>
        <div>
          <Label htmlFor="plan-conditions">Conditions</Label>
          <Input maxLength={10000} {...field('conditions')} />
        </div>
        <div>
          <Label htmlFor="plan-analysisNote">Analysis</Label>
          <textarea
            className="border-input bg-background w-full rounded-md border px-3 py-2"
            rows={3}
            maxLength={10000}
            {...field('analysisNote')}
          />
        </div>
        {sizeError && (
          <p role="alert" data-testid="plan-size-error" className="text-destructive">
            {sizeError}
          </p>
        )}
        {sizing && (
          <Preview
            shares={sizing.shares}
            risk={sizing.risk}
            position={sizing.position}
            target2r={sizing.target2r}
            target3r={sizing.target3r}
            sizeReason={sizing.sizeReason}
            items={sizing.preview}
            ban={sizing.ban}
          />
        )}
        {error && (
          <p role="alert" data-testid="plan-error" className="text-destructive">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" type="button" data-testid="plan-close" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" data-testid="plan-save" disabled={sending}>
            Save
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
