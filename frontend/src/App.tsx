import { lazy, Suspense, useEffect, useState } from 'react';
import { api, whenSignedOut } from './api';
import { clearDrafts } from './trades/drafts';
import { useRoute } from './routes';
import { RoomToday } from './room/RoomToday';
import { BackupWarning } from './backup/BackupWarning';
import { SideMenu } from './SideMenu';
import { SignIn } from './SignIn';
import { ReviewStart } from './trades/ReviewQueue';
import { TradeDetail } from './trades/TradeDetail';
import { TradeList } from './trades/TradeList';
import { Button } from '@/components/ui/button';
import { type Theme, useTheme } from './theme';

// screens other than the trades are loaded when first opened, so the app starts smaller
const AccountPage = lazy(() =>
  import('./account/AccountPage').then((m) => ({ default: m.AccountPage })),
);
const BreaksPage = lazy(() =>
  import('./breaks/BreaksPage').then((m) => ({ default: m.BreaksPage })),
);
const ImportPage = lazy(() =>
  import('./import/ImportPage').then((m) => ({ default: m.ImportPage })),
);
const Lists = lazy(() => import('./lists/Lists').then((m) => ({ default: m.Lists })));
const LimitsPage = lazy(() =>
  import('./rules/LimitsPage').then((m) => ({ default: m.LimitsPage })),
);
const WatchlistPage = lazy(() =>
  import('./plans/WatchlistPage').then((m) => ({ default: m.WatchlistPage })),
);
const PlansPage = lazy(() => import('./plans/PlansPage').then((m) => ({ default: m.PlansPage })));
const PlanDetailPage = lazy(() =>
  import('./plans/PlanDetail').then((m) => ({ default: m.PlanDetailPage })),
);
const AgentEntriesPage = lazy(() =>
  import('./agents/AgentEntriesPage').then((m) => ({ default: m.AgentEntriesPage })),
);
const AgentKeysPage = lazy(() =>
  import('./agents/AgentKeysPage').then((m) => ({ default: m.AgentKeysPage })),
);
const SyncStatus = lazy(() => import('./sync/SyncStatus').then((m) => ({ default: m.SyncStatus })));
const StatisticsPage = lazy(() =>
  import('./performance/StatisticsPage').then((m) => ({ default: m.StatisticsPage })),
);
const SwitchoverPage = lazy(() =>
  import('./switchover/SwitchoverPage').then((m) => ({ default: m.SwitchoverPage })),
);
const MarketPage = lazy(() =>
  import('./research/MarketPage').then((m) => ({ default: m.MarketPage })),
);

function Journal() {
  const route = useRoute();
  const current =
    route.page === 'trade' || route.page === 'review'
      ? 'trades'
      : route.page === 'plan'
        ? 'plans'
        : route.page;
  return (
    <div className="flex flex-col gap-5 md:flex-row md:gap-8">
      <SideMenu current={current} />
      <div className="min-w-0 flex-1">
        <Suspense fallback={<p data-testid="page-loading">Loading…</p>}>
          {route.page === 'trades' && (
            <>
              <RoomToday />
              <TradeList filters={route.filters} />
            </>
          )}
          {route.page === 'trade' && (
            <TradeDetail key={route.id} id={route.id} queue={route.queue === true} />
          )}
          {route.page === 'review' && <ReviewStart />}
          {route.page === 'lists' && <Lists />}
          {route.page === 'sync' && <SyncStatus />}
          {route.page === 'import' && <ImportPage />}
          {route.page === 'switchover' && <SwitchoverPage />}
          {route.page === 'account' && <AccountPage />}
          {route.page === 'limits' && <LimitsPage />}
          {route.page === 'breaks' && <BreaksPage />}
          {route.page === 'market' && <MarketPage />}
          {route.page === 'statistics' && <StatisticsPage />}
          {route.page === 'watchlist' && <WatchlistPage />}
          {route.page === 'plans' && <PlansPage />}
          {route.page === 'plan' && <PlanDetailPage key={route.id} id={route.id} />}
          {route.page === 'agent-entries' && <AgentEntriesPage />}
          {route.page === 'agent-keys' && <AgentKeysPage />}
        </Suspense>
      </div>
    </div>
  );
}

export default function App() {
  const { theme, setTheme } = useTheme();
  // undefined while unknown, null when signed out
  const [username, setUsername] = useState<string | null>();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    whenSignedOut(() => setUsername(null));
    api('/api/sessions/current')
      .then(async (response) => setUsername((await response.json()).username))
      .catch(() => {
        setError('The server cannot be reached.');
        setUsername(null);
      });
  }, []);

  function signedIn(name: string) {
    setError(null);
    setUsername(name);
  }

  async function signOut() {
    try {
      const response = await api('/api/sessions/current', 'DELETE');
      if (!response.ok) throw new Error('refused');
      clearDrafts();
      setError(null);
      setUsername(null);
    } catch {
      setError('Could not sign out. You are still signed in.');
    }
  }

  return (
    <main className="mx-auto max-w-[110rem] px-4 pb-8">
      {/* the frame stays quiet: each screen's own title is the large one */}
      <header className="mb-5 flex items-center justify-between gap-4 border-b py-3">
        <h1 className="text-lg font-semibold tracking-tight">Trading Journal</h1>
        <div className="flex items-center gap-3">
          <label className="text-muted-foreground text-sm">
            Theme{' '}
            <select
              data-testid="theme-select"
              className="bg-card text-card-foreground border-input rounded-md border px-1.5 py-1 text-sm"
              value={theme}
              onChange={(event) => setTheme(event.target.value as Theme)}
            >
              <option value="system">System</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </label>
          {username && (
            <Button variant="secondary" data-testid="account-signout" onClick={signOut}>
              Sign out
            </Button>
          )}
        </div>
      </header>
      {username === undefined && <p data-testid="session-loading">Checking…</p>}
      {username === null && <SignIn onSignedIn={signedIn} initialError={error} />}
      {username && (
        <>
          {error && (
            <p role="alert" data-testid="account-error" className="text-destructive mb-4">
              {error}
            </p>
          )}
          <BackupWarning />
          <Journal />
        </>
      )}
    </main>
  );
}
