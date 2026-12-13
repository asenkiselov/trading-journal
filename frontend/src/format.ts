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
export const STATUSES = { open: 'Open', closed: 'Closed', voided: 'Voided' } as const;
export const DIRECTIONS = { long: 'Long', short: 'Short' } as const;
export const trancheName = (index: number) => (index === 0 ? 'Entry' : `Add ${index}`);
