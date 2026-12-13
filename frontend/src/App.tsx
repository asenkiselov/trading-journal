import { useEffect, useState } from 'react';
import { api, whenSignedOut } from './api';
import { SignIn } from './SignIn';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { type Theme, useTheme } from './theme';

interface Health {
  app: string;
  database: string;
}

function HealthStatus() {
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api('/api/health')
      .then((response) => response.json())
      .then(setHealth)
      .catch(() => setError('The server cannot be reached.'));
  }, []);

  if (error)
    return (
      <p role="alert" data-testid="health-error" className="text-destructive">
        {error}
      </p>
    );
  if (!health) return <p data-testid="health-loading">Checking…</p>;
  return (
    <ul data-testid="health-status">
      <li>App: {health.app}</li>
      <li>Database: {health.database}</li>
    </ul>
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
      setError(null);
      setUsername(null);
    } catch {
      setError('Could not sign out. You are still signed in.');
    }
  }

  return (
    <main className="mx-auto max-w-2xl p-6">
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
          <Card>
            <HealthStatus />
          </Card>
        </>
      )}
    </main>
  );
}
