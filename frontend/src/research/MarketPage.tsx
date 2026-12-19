/**
 * The Market tab: daily and weekly updates drawn as in the mock-up (D8bc-1 to 5). The newest of
 * the chosen period is open; earlier ones are listed. Only the owner shares or stops sharing.
 */
import { useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Tab, Tabs } from '@/components/ui/tabs';
import { useSubmit } from '@/trades/useSubmit';
import { useLoad } from '@/useLoad';
import { NothingFound, useResearchSearch, withWords } from './ResearchSearch';
import { Files } from './AnalysisView';
import { MarketBlocks } from './blocks/MarketBlocks';
import { OpenPositions } from './OpenPositions';
import { SafeMarkdown } from './SafeMarkdown';
import type { AnalysisDetail, AnalysisList } from './types';

type Period = 'daily' | 'weekly';

function Update({ id }: { id: string }) {
  const {
    data,
    error: loadError,
    reload,
  } = useLoad<AnalysisDetail>(`/api/analyses/${encodeURIComponent(id)}`);
  const { send, sending, error } = useSubmit();
  if (loadError) {
    return (
      <p role="alert" data-testid="market-error" className="text-destructive">
        {loadError}
      </p>
    );
  }
  if (!data) return <p>Loading…</p>;
  const latest = data.versions[0];
  const change = (what: 'share' | 'unshare') =>
    void send(async () => {
      await request(`/api/analyses/${encodeURIComponent(id)}/${what}`, 'POST');
      await reload();
    });
  return (
    <article
      data-testid="market-update"
      aria-labelledby="market-update-heading"
      className="space-y-5"
    >
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="space-y-1">
          <h2 id="market-update-heading" className="text-2xl font-bold">
            {latest.title}
          </h2>
          <p className="text-muted-foreground text-sm">
            {latest.date} · {latest.author}
            {data.count > 1 && ` · version ${latest.number}`}
            {!data.mine && data.sharedBy && (
              <span data-testid="market-shared-by"> · shared by {data.sharedBy}</span>
            )}
          </p>
        </div>
        {data.mine && (
          <div className="flex flex-wrap items-center gap-2">
            {data.shared ? (
              <Button
                variant="secondary"
                data-testid="market-unshare"
                disabled={sending}
                onClick={() => change('unshare')}
              >
                Stop sharing
              </Button>
            ) : (
              <Button
                variant="secondary"
                data-testid="market-share"
                disabled={sending}
                onClick={() => change('share')}
              >
                Share with everyone
              </Button>
            )}
          </div>
        )}
      </header>
      {error && (
        <p role="alert" data-testid="market-share-error" className="text-destructive">
          {error}
        </p>
      )}
      {data.mine && !data.shared && latest.shareProposed && (
        <p
          data-testid="market-share-proposed"
          className="border-warn bg-warn-soft text-warn rounded-lg border p-3 text-sm"
        >
          {latest.author} proposed sharing this update with every user. Check it holds nothing
          personal, such as your positions or account, before you share it.
        </p>
      )}
      {data.mine && data.shared && (
        <p className="text-muted-foreground text-sm">
          Shared with every user. They see this update, never your positions or other research.
        </p>
      )}
      <MarketBlocks blocks={latest.blocks} />
      {latest.markdown.trim() && (
        <section className="bg-card text-card-foreground rounded-xl border p-4">
          <SafeMarkdown text={latest.markdown} />
        </section>
      )}
      <Files files={latest.files} />
      <OpenPositions gate={latest.blocks?.gate} />
    </article>
  );
}

export function MarketPage() {
  const [period, setPeriod] = useState<Period>('weekly');
  const [picked, setPicked] = useState<string | null>(null);
  const { words, form } = useResearchSearch('Search market updates');
  const { data, error } = useLoad<AnalysisList>(
    withWords(`/api/analyses?subject=market&period=${period}`, words),
  );
  const items = data?.items ?? [];
  const shown = items.find((i) => i.id === picked) ?? items[0];
  const choose = (next: Period) => {
    setPeriod(next);
    setPicked(null);
  };
  return (
    <section aria-labelledby="market-heading" className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="market-heading" className="text-2xl font-semibold tracking-tight">
          Market
        </h2>
      </div>
      <Tabs aria-label="Period">
        {(['daily', 'weekly'] as const).map((p) => (
          <Tab key={p} selected={period === p} onClick={() => choose(p)}>
            {p === 'daily' ? 'Daily' : 'Weekly'}
          </Tab>
        ))}
      </Tabs>
      {form}
      {error && (
        <p role="alert" data-testid="market-error" className="text-destructive">
          {error}
        </p>
      )}
      {data && !items.length && words && <NothingFound words={words} />}
      {data && !items.length && !words && (
        <p data-testid="market-empty" className="text-muted-foreground">
          No {period} updates yet. An agent with a key sends them; see the README.
        </p>
      )}
      {shown && <Update key={shown.id} id={shown.id} />}
      {items.length > 1 && (
        <section aria-labelledby="market-earlier-heading" className="space-y-2">
          <h2 id="market-earlier-heading" className="text-base font-semibold">
            Other {period} updates
          </h2>
          <ul className="text-sm">
            {items
              .filter((i) => i.id !== shown?.id)
              .map((i) => (
                <li
                  key={i.id}
                  data-testid="market-list-row"
                  data-id={i.id}
                  className="border-t py-1"
                >
                  <Button variant="quiet" className="px-0" onClick={() => setPicked(i.id)}>
                    {i.latest.date} · {i.latest.title}
                    {!i.mine && i.sharedBy && ` · shared by ${i.sharedBy}`}
                  </Button>
                </li>
              ))}
          </ul>
        </section>
      )}
    </section>
  );
}
