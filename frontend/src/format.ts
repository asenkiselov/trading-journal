/** Figures are shown as the server sends them; nothing here does arithmetic in floating point. */

export const NONE = '—';

export const shown = (value: string | number | null | undefined) =>
  value === null || value === undefined || value === '' ? NONE : String(value);

/** "0.04" as "4%", by moving the decimal point. */
export function percent(ratio: string | null) {
  if (ratio === null) return NONE;
  const sign = ratio.startsWith('-') ? '-' : '';
  const [whole, fraction = ''] = ratio.replace('-', '').split('.');
  const digits = fraction.padEnd(2, '0');
  const integer = `${whole}${digits.slice(0, 2)}`.replace(/^0+(?=\d)/, '');
  const rest = digits.slice(2);
  return `${sign}${integer}${rest ? `.${rest}` : ''}%`;
}

export const RESULTS = { open: 'Open', win: 'Win', loss: 'Loss', be: 'Break even' } as const;
export const DIRECTIONS = { long: 'Long', short: 'Short' } as const;
export const trancheName = (index: number) => (index === 0 ? 'Entry' : `Add ${index}`);

const SCALE = 10n ** 8n;

/** Exact sum of decimal strings (shares have up to 8 places), as a plain decimal string. */
export function addDecimals(values: string[]) {
  let total = 0n;
  for (const value of values) {
    const negative = value.startsWith('-');
    const [whole, fraction = ''] = value.replace('-', '').split('.');
    const units = BigInt(whole || '0') * SCALE + BigInt(fraction.padEnd(8, '0').slice(0, 8));
    total += negative ? -units : units;
  }
  const negative = total < 0n;
  const size = negative ? -total : total;
  const fraction = (size % SCALE).toString().padStart(8, '0').replace(/0+$/, '');
  return `${negative ? '-' : ''}${size / SCALE}${fraction ? `.${fraction}` : ''}`;
}
