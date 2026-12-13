import { useEffect, useState } from 'react';
import { api, whenSignedOut } from './api';
import { clearDrafts } from './trades/drafts';
import { useRoute } from './routes';
import { SetupList } from './setups/SetupList';
import { SignIn } from './SignIn';
import { TradeDetail } from './trades/TradeDetail';
import { TradeList } from './trades/TradeList';
import { Button } from '@/components/ui/button';
import { type Theme, useTheme } from './theme';

const PAGES = [
  { page: 'trades', href: '#/trades', label: 'Trades' },
  { page: 'setups', href: '#/setups', label: 'Setups' },
] as const;

function Journal() {
  const route = useRoute();
  const current = route.page === 'setups' ? 'setups' : 'trades';
  return (
    <>
      <nav aria-label="Main" className="mb-4 flex gap-4">
        {PAGES.map((item) => (
          <a
            key={item.page}
            href={item.href}
            data-testid={`nav-${item.page}`}
            aria-current={current === item.page ? 'page' : undefined}
            className="underline-offset-4 aria-[current=page]:font-semibold aria-[current=page]:underline"
          >
            {item.label}
          </a>
        ))}
      </nav>
      {route.page === 'trades' && <TradeList filters={route.filters} />}
      {route.page === 'trade' && <TradeDetail key={route.id} id={route.id} />}
      {route.page === 'setups' && <SetupList />}
    </>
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
    <main className="mx-auto max-w-6xl p-4 sm:p-6">
      <header className="mb-6 flex items-center justify-between gap-4">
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
          <Journal />
        </>
      )}
    </main>
  );
}
