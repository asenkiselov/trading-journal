/** Money text from the server, made easier to read. No arithmetic and no number conversion. */
import { NONE } from './format';

export function money(value: string | null) {
  if (value === null) return NONE;
  const [whole, fraction] = value.split('.');
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return fraction === undefined ? grouped : `${grouped}.${fraction}`;
}

export function sign(value: string | null) {
  if (value === null || !/[1-9]/.test(value)) return 'none';
  return value.startsWith('-') ? 'loss' : 'gain';
}
