/** Sending a plan, with the server's refusals by field (naming_conventions: fieldErrors). */
import { useState } from 'react';
import { ApiError, request } from '@/api';
import { useSubmit } from '@/trades/useSubmit';
import { planBody, type PlanDetail, type PlanValues } from './types';

const FIELDS: Record<string, keyof PlanValues> = {
  symbol: 'symbol',
  entry: 'entry',
  stop: 'stop',
  account: 'account',
  broker: 'broker',
  setupId: 'setupId',
  verdict: 'verdict',
  conditions: 'conditions',
  analysisNote: 'analysisNote',
};

function byField(problem: unknown) {
  const found: Record<string, string> = {};
  if (problem instanceof ApiError && Array.isArray(problem.detail)) {
    for (const item of problem.detail as { loc?: unknown[]; msg?: string }[]) {
      const name = FIELDS[String(item.loc?.[1])];
      if (name && item.msg) found[name] = item.msg;
    }
  }
  return found;
}

export function usePlanSave() {
  const { send, sending, error, setError } = useSubmit();
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const save = (path: string, method: string, values: PlanValues, done: (d: PlanDetail) => void) =>
    send(async () => {
      setFieldErrors({});
      try {
        done(await request<PlanDetail>(path, method, planBody(values)));
      } catch (problem) {
        setFieldErrors(byField(problem));
        throw problem;
      }
    });

  const reset = () => {
    setError(null);
    setFieldErrors({});
  };
  return { save, sending, error, fieldErrors, reset };
}
