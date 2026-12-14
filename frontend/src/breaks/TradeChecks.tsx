import { Card } from '@/components/ui/card';
import { trancheName } from '@/format';
import { BreakRow } from './BreakRow';
import { figure, figureNames, ruleOf } from './names';
import type { Check, TradeChecksView } from './types';
import { useBreaks, useFresh } from './useBreaks';

const about = (check: Check) =>
  ruleOf(check.rule).name + (check.tranche === null ? '' : `, ${trancheName(check.tranche)}`);

/** One trade against the rules: breaks first, then what is missing, then the rest. */
export function TradeChecks({ tradeId }: { tradeId: string }) {
  const checks = useFresh<TradeChecksView>(
    `/api/rules/checks?tradeId=${encodeURIComponent(tradeId)}`,
  );
  const breaks = useBreaks(tradeId);
  const error = checks.error ?? breaks.error;
  const found = breaks.data?.items ?? [];
  const open = found.filter((item) => item.state !== 'cleared');
  const cleared = found.filter((item) => item.state === 'cleared');
  const which = (status: Check['status']) =>
    checks.data?.checks.filter((check) => check.status === status) ?? [];
  const unknown = which('cannot_evaluate');

  return (
    <section aria-labelledby="trade-checks-heading" className="space-y-3 text-sm">
      <h3 id="trade-checks-heading" className="text-base font-semibold">
        Rule checks
      </h3>
      {error && (
        <p role="alert" data-testid="trade-checks-error" className="text-destructive">
          The rule checks could not be loaded. {error}
        </p>
      )}
      {breaks.data?.failedAt && (
        <p role="alert" data-testid="trade-checks-stale" className="text-destructive">
          The last check failed, so the breaks may be out of date.
        </p>
      )}
      {open.map((item) => (
        <BreakRow key={item.id} item={item} />
      ))}
      {checks.data?.judged === false && (
        <p data-testid="trade-checks-none">This trade is voided, so it is not checked.</p>
      )}
      {checks.data?.judged && (
        <>
          {checks.data.retrospective && (
            <p data-testid="trade-checks-retrospective" className="text-muted-foreground">
              {checks.data.limitsSet
                ? 'From before your first limits, so it is judged by the current limits.'
                : 'No limits are saved yet. Only the rules without a number are checked.'}
            </p>
          )}
          {unknown.length > 0 && (
            <Card data-testid="trade-checks-unknown" className="p-4">
              <h4 className="mb-1 font-semibold">Could not be checked ({unknown.length})</h4>
              <ul className="list-disc pl-5">
                {unknown.map((check, index) => (
                  <li key={index}>
                    {about(check)}: missing {check.missing.join('; ')}
                  </li>
                ))}
              </ul>
            </Card>
          )}
          <Folded id="passed" title="Passed" checks={which('ok')} />
          <Folded id="no-limit" title="No limit set" checks={which('not_checked')} />
        </>
      )}
      {cleared.length > 0 && (
        <details data-testid="trade-checks-cleared">
          <summary>Cleared by correction ({cleared.length})</summary>
          <div className="mt-2 space-y-2">
            {cleared.map((item) => (
              <BreakRow key={item.id} item={item} />
            ))}
          </div>
        </details>
      )}
    </section>
  );
}

function Folded({ id, title, checks }: { id: string; title: string; checks: Check[] }) {
  if (checks.length === 0) return null;
  return (
    <details data-testid={`trade-checks-${id}`}>
      <summary>
        {title} ({checks.length})
      </summary>
      <ul className="mt-1 list-disc pl-5">
        {checks.map((check, index) => (
          <li key={index}>
            {about(check)}
            {check.status === 'ok' && check.actual !== null && <Figures check={check} />}
            {check.enteredLate && ' (stop entered late)'}
          </li>
        ))}
      </ul>
    </details>
  );
}

function Figures({ check }: { check: Check }) {
  const [limitName, actualName] = figureNames(check.rule);
  return (
    <>
      : {actualName.toLowerCase()} {figure(check.actual, check.unit, check.limit)}
      {check.limit !== null &&
        `, ${limitName.toLowerCase()} ${figure(check.limit, check.unit, check.actual)}`}
    </>
  );
}
