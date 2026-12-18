import { request } from '@/api';
import { Card } from '@/components/ui/card';
import { useSubmit } from '@/trades/useSubmit';
import type { Setup } from '@/types';
import { useLoad } from '@/useLoad';
import type { ImportState, SetupText } from './types';

/** Each different setup text of the workbook is told its meaning once. */
export function SetupMapping({
  texts,
  onChanged,
}: {
  texts: SetupText[];
  onChanged: (state: ImportState) => void;
}) {
  const { data, reload } = useLoad<{ items: Setup[] }>('/api/setups');
  const { send, sending, error } = useSubmit();
  const setups = data?.items.filter((s) => !s.retired) ?? [];
  const known = new Set(setups.map((s) => s.name.toLowerCase()));

  function choose(text: string, value: string) {
    void send(async () => {
      let setupId: string | null = value === 'none' ? null : value;
      if (value === 'new') {
        setupId = (await request<Setup>('/api/setups', 'POST', { name: text })).id;
        await reload();
      }
      const body = { text, setupId, noPlan: value === 'none' };
      onChanged(await request<ImportState>('/api/import/setup-map', 'PUT', body));
    });
  }

  return (
    <Card data-testid="import-setups" className="space-y-2 p-4 text-sm">
      <h3 className="text-base font-semibold">Setup names</h3>
      {error && (
        <p role="alert" data-testid="import-setups-error" className="text-destructive">
          {error}
        </p>
      )}
      <ul className="space-y-2">
        {texts.map((item) => (
          <li
            key={item.text}
            data-testid="import-setup-row"
            className="flex flex-wrap items-center gap-2"
          >
            <span className="min-w-0 flex-1 break-words">
              {item.text || '(empty)'} · {item.rows} {item.rows === 1 ? 'row' : 'rows'}
            </span>
            <select
              aria-label={`Meaning of “${item.text || '(empty)'}”`}
              data-testid="import-setup-choice"
              className="bg-card text-card-foreground max-w-full rounded-md border p-1"
              disabled={sending || !data}
              value={item.noPlan ? 'none' : (item.setupId ?? '')}
              onChange={(event) => choose(item.text, event.target.value)}
            >
              <option value="" disabled>
                Choose…
              </option>
              <option value="none">No plan</option>
              {setups.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
              {item.text && item.text.length <= 60 && !known.has(item.text.toLowerCase()) && (
                <option value="new">Add as a new setup</option>
              )}
            </select>
          </li>
        ))}
      </ul>
    </Card>
  );
}
