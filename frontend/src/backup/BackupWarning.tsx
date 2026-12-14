import { Card } from '@/components/ui/card';
import { easternTime } from '@/easternTime';
import { useBackup } from './useBackup';

/** Shown on every screen. A server that cannot answer is reported by the screens themselves. */
export function BackupWarning() {
  const { data } = useBackup();
  if (!data?.overdue) return null;
  return (
    <Card role="alert" data-testid="backup-warning" className="border-destructive mb-4 p-3 text-sm">
      <p className="text-destructive font-semibold">Your journal is not backed up.</p>
      <p>
        Last good backup: {data.lastSuccess ? easternTime(data.lastSuccess) : 'never'}. See{' '}
        <a href="#/sync">Sync</a>.
      </p>
    </Card>
  );
}
