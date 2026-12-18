/** What agents sent: every write, allowed or refused, newest first, 50 a page (API-P1-003). */
import { useId, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Select } from '@/components/ui/select';
import { easternTime } from '@/easternTime';
import { useLoad } from '@/useLoad';
import type { ActivityPage, ActivityRow } from './types';

/** The routes agents may write to, in words; any other shows as method and route. */
const WHAT: Record<string, string> = {
  'POST /api/plans': 'Added a plan',
  'PUT /api/plans/{plan_id}': 'Changed a plan',
  'POST /api/plans/size': 'Worked out a position size',
  'POST /api/watchlist': 'Added to the watchlist',
  'PATCH /api/watchlist/{entry_id}': 'Changed a watchlist entry',
  'POST /api/sync': 'Asked for a sync',
  'POST /api/trades/{trade_id}/agent-entries': 'Offered a value for a trade',
  'POST /api/rules/sectors/agent-entries': 'Offered a sector',
  'POST /api/analyses': 'Uploaded research',
  'POST /api/bars': 'Uploaded price bars',
};

const REFUSED: Record<number, string> = {
  401: 'Refused: the key is not valid (revoked?)',
  403: 'Refused: agents cannot do this',
  405: 'Refused: not a way agents can send this',
  404: 'Refused: not found',
  409: 'Refused: it conflicts with what is there',
  413: 'Refused: too large',
  422: 'Refused: what was sent was not valid',
  429: 'Refused: too many at once',
};

const what = (row: ActivityRow) =>
  WHAT[`${row.method} ${row.route}`] ?? `${row.method} ${row.route}`;

function result(status: number) {
  if (status < 300) return 'Done';
  return REFUSED[status] ?? `Failed (${status})`;
}

export function AgentActivity() {
  const [page, setPage] = useState(1);
  const [keyName, setKeyName] = useState('');
  const filterId = useId();
  const path =
    `/api/agent-activity?page=${page}` + (keyName ? `&keyName=${encodeURIComponent(keyName)}` : '');
  const { data, error } = useLoad<ActivityPage>(path);
  const pick = (name: string) => {
    setKeyName(name);
    setPage(1);
  };
  return (
    <section aria-labelledby="agent-activity-heading" className="space-y-3 text-sm">
      <h2 id="agent-activity-heading" className="text-base font-semibold">
        Activity
      </h2>
      <p className="text-muted-foreground">
        Every change an agent sent, also those refused: when, which key, what and the result. Kept
        400 days.
      </p>
      {data && data.keys.length > 1 && (
        <div className="flex items-center gap-2">
          <label htmlFor={filterId}>Key</label>
          <Select
            id={filterId}
            data-testid="agent-activity-filter"
            value={keyName}
            onChange={(event) => pick(event.target.value)}
            className="w-auto"
          >
            <option value="">All keys</option>
            {data.keys.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </Select>
        </div>
      )}
      {error && (
        <p role="alert" data-testid="agent-activity-error" className="text-destructive">
          {error}
        </p>
      )}
      {data && data.items.length === 0 && (
        <p data-testid="agent-activity-empty">
          {keyName ? `Nothing from ${keyName} here.` : 'No agent has sent anything yet.'}
        </p>
      )}
      {data && data.items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <caption className="sr-only">What agents sent, newest first</caption>
            <thead>
              <tr>
                <th scope="col">When</th>
                <th scope="col">Key</th>
                <th scope="col">What</th>
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((row, index) => (
                <tr
                  key={`${row.at}-${index}`}
                  data-testid="agent-activity-row"
                  className={row.status >= 300 ? 'text-destructive' : undefined}
                >
                  <td>{easternTime(row.at)}</td>
                  <td>{row.key}</td>
                  <td>{what(row)}</td>
                  <td>{result(row.status)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="flex gap-2">
        {page > 1 && (
          <Button
            variant="secondary"
            data-testid="agent-activity-newer"
            onClick={() => setPage(page - 1)}
          >
            Newer
          </Button>
        )}
        {data?.next && (
          <Button
            variant="secondary"
            data-testid="agent-activity-more"
            onClick={() => setPage(data.next!)}
          >
            Older
          </Button>
        )}
      </div>
    </section>
  );
}
