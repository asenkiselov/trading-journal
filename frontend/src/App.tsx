import { useEffect, useState } from 'react';
import { AccountPage } from './account/AccountPage';
import { api, whenSignedOut } from './api';
import { clearDrafts } from './trades/drafts';
import { useRoute } from './routes';
import { RoomToday } from './room/RoomToday';
import { BreaksPage } from './breaks/BreaksPage';
import { BackupWarning } from './backup/BackupWarning';
import { ImportPage } from './import/ImportPage';
import { Lists } from './lists/Lists';
import { LimitsPage } from './rules/LimitsPage';
import { SideMenu } from './SideMenu';
import { WatchlistPage } from './plans/WatchlistPage';
import { PlansPage } from './plans/PlansPage';
import { PlanDetailPage } from './plans/PlanDetail';
import { AgentEntriesPage } from './agents/AgentEntriesPage';
import { AgentKeysPage } from './agents/AgentKeysPage';
import { SignIn } from './SignIn';
import { SyncStatus } from './sync/SyncStatus';
import { StatisticsPage } from './performance/StatisticsPage';
import { SwitchoverPage } from './switchover/SwitchoverPage';
import { MarketPage } from './research/MarketPage';
import { ReviewStart } from './trades/ReviewQueue';
import { TradeDetail } from './trades/TradeDetail';
import { TradeList } from './trades/TradeList';
import { Button } from '@/components/ui/button';
import { type Theme, useTheme } from './theme';

function Journal() {
  const route = useRoute();
  const current =
    route.page === 'trade' || route.page === 'review'
      ? 'trades'
      : route.page === 'plan'
        ? 'plans'
        : route.page;
  return (
    <div className="flex flex-col gap-4 md:flex-row">
      <SideMenu current={current} />
      <div className="min-w-0 flex-1">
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
    <main className="mx-auto max-w-[110rem] p-4">
      <header className="mb-4 flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">Trading Journal</h1>
        <div className="flex items-center gap-4">
          <label className="text-muted-foreground text-sm">
            Theme{' '}
            <select
              data-testid="theme-select"
              className="bg-card text-card-foreground rounded-md border p-1"
              value={theme}
              onChange={(event) => setTheme(event.target.value as Theme)}
            >
              <option value="system">System</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </label>
          {username && (
            <Button data-testid="account-signout" onClick={signOut}>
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
