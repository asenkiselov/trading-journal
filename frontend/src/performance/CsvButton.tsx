/** "Download CSV" beside a Statistics table (PERF-P1-003): saves every row the server sent for
 * the filters shown, also those a "Show all" button still hides. */
import { Button } from '@/components/ui/button';
import { download } from './csv';

export function CsvButton({
  testId,
  id,
  name,
  what,
  make,
}: {
  testId: string;
  /** which of several tables, as data-id */
  id?: string;
  /** the file name before its date */
  name: string;
  /** the table, for the button's accessible name */
  what: string;
  make: () => string;
}) {
  return (
    <Button
      variant="secondary"
      type="button"
      data-testid={testId}
      data-id={id}
      aria-label={`Download CSV: ${what}`}
      onClick={() => download(name, make())}
    >
      Download CSV
    </Button>
  );
}
