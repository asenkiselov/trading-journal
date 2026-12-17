/** The way between screens: down the side, or across the top on a narrow window. */
import { useAgentEntries } from './agents/AgentEntriesPage';
import { useBreaks } from './breaks/useBreaks';

const PAGES = [
  { page: 'trades', href: '#/trades', label: 'Trades' },
  { page: 'statistics', href: '#/statistics', label: 'Statistics' },
  { page: 'market', href: '#/market', label: 'Market' },
  { page: 'watchlist', href: '#/watchlist', label: 'Watchlist' },
  { page: 'plans', href: '#/plans', label: 'Plans' },
  { page: 'breaks', href: '#/breaks', label: 'Breaks' },
  { page: 'agent-entries', href: '#/agent-entries', label: 'From agents' },
  { page: 'account', href: '#/account', label: 'Account' },
  { page: 'limits', href: '#/limits', label: 'Limits' },
  { page: 'lists', href: '#/lists', label: 'Lists' },
  { page: 'sync', href: '#/sync', label: 'Sync' },
  { page: 'import', href: '#/import', label: 'Import' },
  { page: 'switchover', href: '#/switchover', label: 'Switch-over' },
  { page: 'agent-keys', href: '#/agent-keys', label: 'Agent keys' },
] as const;

export function SideMenu({ current }: { current: (typeof PAGES)[number]['page'] }) {
  // shown on every screen, so that a break is seen soon after it happens
  const waiting = useBreaks().data?.counts?.unexplained ?? 0;
  const offered = useAgentEntries().data?.pending ?? 0;
  return (
    <nav aria-label="Main" className="flex flex-wrap gap-1 md:w-40 md:shrink-0 md:flex-col">
      {PAGES.map((item) => (
        <a
          key={item.page}
          href={item.href}
          data-testid={`nav-${item.page}`}
          aria-current={current === item.page ? 'page' : undefined}
          className="aria-[current=page]:bg-card aria-[current=page]:border-accent rounded-md border border-transparent px-3 py-2 text-sm aria-[current=page]:font-semibold"
        >
          {item.label}
          {item.page === 'agent-entries' && offered > 0 && (
            <span data-testid="nav-agent-entries-count" className="font-semibold">
              {' '}
              {offered}
              <span className="sr-only"> waiting for you</span>
            </span>
          )}
          {item.page === 'breaks' && waiting > 0 && (
            <span data-testid="nav-breaks-count" className="text-loss font-semibold">
              {' '}
              {waiting}
              <span className="sr-only"> without a reason</span>
            </span>
          )}
        </a>
      ))}
    </nav>
  );
}
