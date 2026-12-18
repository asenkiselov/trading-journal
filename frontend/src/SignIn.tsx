import { type FormEvent, useState } from 'react';
import { api } from './api';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

interface Props {
  onSignedIn: (username: string) => void;
  initialError: string | null;
}

export function SignIn({ onSignedIn, initialError }: Props) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(initialError);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSending(true);
    setError(null);
    try {
      const response = await api('/api/sessions', 'POST', { username, password });
      if (response.ok) return onSignedIn((await response.json()).username);
      if (response.status === 401) setError((await response.json()).detail);
      else if (response.status === 422) setError('Check the username and password.');
      else setError('Sign-in failed. Try again.');
    } catch {
      setError('The server cannot be reached.');
    }
    setPassword('');
    setSending(false);
  }

  return (
    <Card className="mx-auto max-w-sm">
      <form onSubmit={submit} className="space-y-4">
        <h2 className="text-2xl font-semibold tracking-tight">Sign in</h2>
        <div>
          <Label htmlFor="username">Username</Label>
          <Input
            id="username"
            data-testid="signin-username"
            autoComplete="username"
            autoCapitalize="none"
            required
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            data-testid="signin-password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>
        {error && (
          <p role="alert" data-testid="signin-error" className="text-destructive text-sm">
            {error}
          </p>
        )}
        <Button type="submit" data-testid="signin-submit" disabled={sending} className="w-full">
          Sign in
        </Button>
      </form>
    </Card>
  );
}
