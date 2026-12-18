import { Amount } from '@/Amount';
import { Card } from '@/components/ui/card';
import { percent } from '@/format';
import { money } from '@/money';
import { tradeHref } from '@/routes';
import type { Report } from './types';

export function ImportReport({ report }: { report: Report }) {
  const { counts } = report;
  const different = report.trades.filter((t) => t.reasons.length > 0);
  return (
    <Card data-testid="import-report" className="space-y-3 p-4 text-sm">
      <h3 className="text-base font-semibold">Report</h3>
      <p>
        {counts.matched} {counts.matched === 1 ? 'row' : 'rows'} matched
        {report.matchedAutomatically &&
          ` (${percent(report.matchedAutomatically)} of the rows by themselves)`}
        , {counts.unmatched} unmatched, {counts.skipped} skipped, {counts.unreadable} unreadable.
      </p>
      <p>
        Net result of the matched trades: workbook {money(report.workbookNet)}, app{' '}
        {money(report.appNet)} USD.
      </p>
      {report.withoutNet > 0 && (
        <p>
          Not in these two totals: {report.withoutNet}{' '}
          {report.withoutNet === 1 ? 'trade' : 'trades'} with no net result in the workbook.
        </p>
      )}
      {report.rowsWithoutStop.length > 0 && (
        <p>
          No stop was read from rows {report.rowsWithoutStop.join(', ')}. If the cells hold
          formulas, open and save the file in Excel, then upload it again.
        </p>
      )}
      {report.historyFrom && <p>The app's history starts on {report.historyFrom}.</p>}
      {different.length === 0 ? (
        <p data-testid="import-no-differences">No trade differs by more than 1.00 USD.</p>
      ) : (
        <ul className="space-y-2">
          {different.map((trade) => (
            <li key={trade.tradeId} data-testid="import-difference" className="border-t pt-2">
              <a className="font-semibold underline" href={tradeHref(trade.tradeId)}>
                {trade.symbol} {trade.entryDate}
              </a>{' '}
              (row {trade.rows.join(', ')}): app <Amount value={trade.app} />
              {trade.workbook !== null && (
                <>
                  , workbook <Amount value={trade.workbook} />, difference{' '}
                  <Amount value={trade.difference!} />
                </>
              )}
              <span className="block">{trade.reasons.join('; ')}</span>
            </li>
          ))}
        </ul>
      )}
      {report.withoutRow.length > 0 && (
        <div data-testid="import-without-row">
          <p>Entries in the app with no row in the workbook:</p>
          <ul className="list-disc pl-5">
            {report.withoutRow.map((entry) => (
              <li key={entry.ref}>
                {entry.symbol} on {entry.date}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
