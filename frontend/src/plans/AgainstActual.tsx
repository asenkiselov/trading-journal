/** A plan beside what was done: entry, stop and size of the first entry (PLAN-P1-001, D10da-5).
 * The server works out every figure; here they are only put into words. */
import { NONE, percent, trancheName } from '@/format';
import { money } from '@/money';
import type { Comparison } from './types';

const plus = (value: string) => (value.startsWith('-') ? value : `+${value}`);
const size = (value: string) => value.replace(/^-/, '');
// no float: a decimal string is zero when it has no digit other than 0
const isZero = (value: string) => !/[1-9]/.test(value);

function entryChange(c: Comparison['entry']) {
  if (isZero(c.difference)) return 'as planned';
  const way = c.difference.startsWith('-') ? 'worse' : 'better';
  return `${money(size(c.difference))} ${way} (${plus(percent(c.percent))})`;
}

function stopChange(c: Comparison['stop']) {
  const d = c.distance;
  if (!d) return NONE;
  if (isZero(d.change)) return 'same distance from the entry';
  const way = d.change.startsWith('-') ? 'tighter' : 'wider';
  // the words give the direction; the percent of the planned distance is a size only
  const share = d.percent === null ? '' : ` (${percent(size(d.percent))})`;
  return `${money(size(d.change))} ${way}${share}`;
}

export function AgainstActual({ compared }: { compared: Comparison }) {
  const { entry, stop, shares, adds } = compared;
  const rows: [string, string, string, string][] = [
    ['Entry', money(entry.planned), money(entry.actual), entryChange(entry)],
    [
      'Stop',
      money(stop.planned),
      stop.actual === null ? (stop.why ?? 'not set') : money(stop.actual),
      stopChange(stop),
    ],
    [
      'Shares',
      shares.planned === null ? 'no size' : String(shares.planned),
      shares.actual,
      shares.difference ?? NONE,
    ],
  ];
  return (
    <div className="space-y-1">
      <table data-testid="plan-actual" className="w-full text-sm tabular-nums">
        <caption className="text-left font-medium">Plan against the first entry</caption>
        <thead>
          <tr className="text-muted-foreground border-b text-left">
            {['', 'Planned', 'Actual', 'Difference'].map((name) => (
              <th key={name} scope="col" className="px-2 py-1 font-medium">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, ...values]) => (
            <tr key={name} className="border-b last:border-0">
              <td className="px-2 py-1">{name}</td>
              {values.map((value, index) => (
                <td key={index} className="px-2 py-1">
                  {value}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {adds.length > 0 && (
        <p data-testid="plan-actual-adds" className="text-muted-foreground text-xs">
          {`Not compared: ${adds
            .map((a, i) => `${trancheName(i + 1)}, ${a.quantity} shares at ${money(a.avgEntry)}`)
            .join('; ')}.`}
        </p>
      )}
    </div>
  );
}
