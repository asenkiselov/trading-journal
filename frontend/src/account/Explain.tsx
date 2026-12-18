/** What may make up a difference from IBKR (CAP-P1-002; D10db-6). Suggestions only. */
import { useLoad } from '@/useLoad';

type Explained = {
  since: string | null;
  change: string | null;
  summary: string | null;
  suggestions: { date: string; kind: string; amount: string; text: string; close: boolean }[];
  /** items near that day the app holds but cannot count (no dollar rate) */
  notCounted: string[];
  /** report lines a sync left out on a run covering that day, of any account */
  skipped: string[];
};

export function Explain({ broker, account }: { broker: string; account: string }) {
  const query = new URLSearchParams({ broker, account });
  const { data, error } = useLoad<Explained>(`/api/account/explain?${query}`);
  if (error)
    return <p className="text-destructive">{`The explanation could not be loaded: ${error}`}</p>;
  if (!data?.since) return null;
  // with no move known, items are set beside the difference itself
  const target = data.change === null ? 'the difference' : 'the move';
  return (
    <div data-testid="explain" className="space-y-2">
      <p data-testid="explain-summary">{data.summary}</p>
      {data.suggestions.length > 0 && (
        <>
          <p>{`Items the app counts around that day, closest to ${target} first. Something only IBKR has, such as a dividend the app never received, cannot be listed here.`}</p>
          <ul className="list-disc pl-5">
            {data.suggestions.map((s, index) => (
              <li key={index} data-testid="explain-suggestion" className="tabular-nums">
                {`${s.date}: ${s.text} (${s.amount} USD${s.close ? `, about the same as ${target}` : ''})`}
              </li>
            ))}
          </ul>
        </>
      )}
      {data.notCounted.length > 0 && (
        <div data-testid="explain-not-counted">
          <p>Held but not counted by the app:</p>
          <ul className="list-disc pl-5">
            {data.notCounted.map((line, index) => (
              <li key={index}>{line}</li>
            ))}
          </ul>
        </div>
      )}
      {data.skipped.length > 0 && (
        <div data-testid="explain-skipped">
          <p>Report lines a sync of that day did not store (for any of your accounts):</p>
          <ul className="list-disc pl-5">
            {data.skipped.map((line, index) => (
              <li key={index}>{line}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-muted-foreground">Nothing is changed: these are only places to look.</p>
    </div>
  );
}
