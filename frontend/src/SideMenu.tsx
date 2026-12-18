/** The way between screens, grouped by what you go to them for: down the side, or folded under a
 * Menu button on a narrow window. */
import { useState } from 'react';
import { useAgentEntries } from './agents/AgentEntriesPage';
import { useBreaks } from './breaks/useBreaks';
import { cn } from '@/lib/utils';

const GROUPS = [
  {
    name: 'Today',
    pages: [
      { page: 'trades', href: '#/trades', label: 'Trades' },
      { page: 'breaks', href: '#/breaks', label: 'Breaks' },
      { page: 'agent-entries', href: '#/agent-entries', label: 'From agents' },
    ],
  },
  {
    name: 'Analysis',
    pages: [
      { page: 'statistics', href: '#/statistics', label: 'Statistics' },
      { page: 'market', href: '#/market', label: 'Market' },
      { page: 'watchlist', href: '#/watchlist', label: 'Watchlist' },
      { page: 'plans', href: '#/plans', label: 'Plans' },
    ],
  },
  {
    name: 'Set-up',
    pages: [
      { page: 'limits', href: '#/limits', label: 'Limits' },
      { page: 'lists', href: '#/lists', label: 'Lists' },
      { page: 'account', href: '#/account', label: 'Account' },
      { page: 'sync', href: '#/sync', label: 'Sync' },
      { page: 'import', href: '#/import', label: 'Import' },
      { page: 'switchover', href: '#/switchover', label: 'Switch-over' },
      { page: 'agent-keys', href: '#/agent-keys', label: 'Agent keys' },
    ],
  },
] as const;

type Page = (typeof GROUPS)[number]['pages'][number]['page'];

export function SideMenu({ current }: { current: Page }) {
  // shown on every screen, so that a break is seen soon after it happens
  const waiting = useBreaks().data?.counts?.unexplained ?? 0;
  const offered = useAgentEntries().data?.pending ?? 0;
  const [open, setOpen] = useState(false);
  // a screen chosen from the open menu closes it again
  const [shown, setShown] = useState(current);
  if (shown !== current) {
    setShown(current);
    setOpen(false);
  }
  const here = GROUPS.flatMap((g) => [...g.pages] as { page: Page; label: string }[]).find(
    (p) => p.page === current,
  )?.label;
  return (
    <nav aria-label="Main" className="md:w-44 md:shrink-0">
      <button
        type="button"
        data-testid="nav-toggle"
        aria-expanded={open}
        aria-controls="nav-items"
        onClick={() => setOpen(!open)}
        className="bg-card focus-visible:outline-accent flex w-full items-center justify-between gap-3 rounded-md border px-3 py-2 text-sm font-medium focus-visible:outline-2 md:hidden"
      >
        <span className="flex items-center gap-2">
          <svg
            aria-hidden="true"
            viewBox="0 0 10 6"
            className={cn(
              'h-1.5 w-2.5 transition-transform motion-reduce:transition-none',
              open && 'rotate-180',
            )}
          >
            <path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.5" />
          </svg>
          Menu: {here}
        </span>
        {waiting > 0 && (
          <span className="text-loss font-semibold">
            {waiting} {waiting === 1 ? 'break' : 'breaks'} without a reason
          </span>
        )}
      </button>
      <div
        id="nav-items"
        data-testid="nav-items"
        data-open={open}
        className={cn('mt-2 space-y-4 md:mt-0 md:block', open ? 'block' : 'hidden')}
      >
        {GROUPS.map((group) => (
          <div key={group.name}>
            <p aria-hidden="true" className="text-muted-foreground mb-1 px-3 text-xs font-medium">
              {group.name}
            </p>
            <ul
              aria-label={group.name}
              className="grid grid-cols-2 gap-0.5 sm:grid-cols-3 md:block"
            >
              {group.pages.map((item) => (
                <li key={item.page}>
                  <a
                    href={item.href}
                    data-testid={`nav-${item.page}`}
                    aria-current={current === item.page ? 'page' : undefined}
                    className="hover:bg-card aria-[current=page]:border-accent aria-[current=page]:bg-card focus-visible:outline-accent flex items-baseline justify-between gap-2 border-l-2 border-transparent px-3 py-1.5 text-sm focus-visible:outline-2 aria-[current=page]:font-semibold"
                  >
                    {item.label}
                    {item.page === 'agent-entries' && offered > 0 && (
                      <span data-testid="nav-agent-entries-count" className="font-semibold">
                        {offered}
                        <span className="sr-only"> waiting for you</span>
                      </span>
                    )}
                    {item.page === 'breaks' && waiting > 0 && (
                      <span data-testid="nav-breaks-count" className="text-loss font-semibold">
                        {waiting}
                        <span className="sr-only"> without a reason</span>
                      </span>
                    )}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </nav>
  );
}
