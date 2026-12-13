import { useEffect, useState } from 'react';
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
    fetch('/api/health')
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
  return (
    <main className="mx-auto max-w-2xl p-6">
      <header className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Trading Journal</h1>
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
      </header>
      <Card>
        <HealthStatus />
      </Card>
    </main>
  );
}
