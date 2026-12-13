/** Screens are addressed after the "#", so reload and back work without server routes. */
import { useEffect, useState } from 'react';

export const FILTERS = ['status', 'symbol', 'from', 'to', 'direction', 'setupId'] as const;
export type Filters = Partial<Record<(typeof FILTERS)[number], string>>;
export type Route =
  | { page: 'trades'; filters: Filters }
  | { page: 'trade'; id: string }
  | { page: 'setups' }
  | { page: 'sync' };

export function query(filters: Filters) {
  const params = new URLSearchParams();
  for (const name of FILTERS) if (filters[name]) params.set(name, filters[name]);
  const text = params.toString();
  return text ? `?${text}` : '';
}

export const tradesHref = (filters: Filters = {}) => `#/trades${query(filters)}`;
export const tradeHref = (id: string) => `#/trades/${encodeURIComponent(id)}`;

export function parseRoute(hash: string): Route {
  const [path, search = ''] = hash.replace(/^#\/?/, '').split('?');
  const [first, id] = path.split('/');
  if (first === 'setups') return { page: 'setups' };
  if (first === 'sync') return { page: 'sync' };
  if (first === 'trades' && id) return { page: 'trade', id: decodeURIComponent(id) };
  const params = new URLSearchParams(search);
  const filters: Filters = {};
  for (const name of FILTERS) {
    const value = params.get(name);
    if (value) filters[name] = value;
  }
  return { page: 'trades', filters };
}

export function useRoute() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const changed = () => setHash(location.hash);
    addEventListener('hashchange', changed);
    changed();
    return () => removeEventListener('hashchange', changed);
  }, []);
  return parseRoute(hash);
}
