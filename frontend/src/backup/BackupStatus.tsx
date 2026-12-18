import { Card } from '@/components/ui/card';
import { easternTime } from '@/easternTime';
import { useBackup } from './useBackup';

export function BackupStatus() {
  const { data, error, missing } = useBackup();
  if (error && !missing) {
    return (
      <p data-testid="sync-backup-error" className="text-destructive text-sm">
        The backup state could not be read.
      </p>
    );
  }
  if (!data?.enabled) return null;
  return (
    <Card data-testid="sync-backup" className="p-4 text-sm">
      <h3 className="mb-1 text-base font-semibold">Backup</h3>
      <p>
        {data.lastSuccess
          ? `Last good backup: ${easternTime(data.lastSuccess)}, ${((data.lastSize ?? 0) / 1e6).toFixed(1)} MB.`
          : 'No backup has succeeded yet.'}
      </p>
      {data.lastError && <p className="text-destructive">{data.lastError}</p>}
    </Card>
  );
}
