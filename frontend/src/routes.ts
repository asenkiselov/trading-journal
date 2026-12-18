/** Screens are addressed after the "#", so reload and back work without server routes. */
import { useEffect, useState } from 'react';

export const FILTERS = ['status', 'symbol', 'from', 'to', 'direction', 'setupId'] as const;
export type Filters = Partial<Record<(typeof FILTERS)[number], string>>;
export type Route =
  | { page: 'trades'; filters: Filters }
  | { page: 'trade'; id: string; queue?: true }
  | { page: 'review' }
  | { page: 'lists' }
  | { page: 'sync' }
  | { page: 'import' }
  | { page: 'switchover' }
  | { page: 'account' }
  | { page: 'limits' }
  | { page: 'breaks' }
  | { page: 'watchlist' }
  | { page: 'market' }
  | { page: 'statistics' }
  | { page: 'plans' }
  | { page: 'plan'; id: string }
  | { page: 'agent-entries' }
  | { page: 'agent-keys' };

export function query(filters: Filters) {
  const params = new URLSearchParams();
  for (const name of FILTERS) if (filters[name]) params.set(name, filters[name]);
  const text = params.toString();
  return text ? `?${text}` : '';
}

export const tradesHref = (filters: Filters = {}) => `#/trades${query(filters)}`;
export const planHref = (id: string) => `#/plans/${encodeURIComponent(id)}`;
export const tradeHref = (id: string) => `#/trades/${encodeURIComponent(id)}`;
/** a trade opened from the needs-review queue (TRD-P1-003) */
export const reviewHref = (id: string) => `${tradeHref(id)}?queue=review`;

export function parseRoute(hash: string): Route {
  const [path, search = ''] = hash.replace(/^#\/?/, '').split('?');
  const [first, id] = path.split('/');
  // "setups" was the screen's address before the other lists joined it
  if (first === 'lists' || first === 'setups') return { page: 'lists' };
  if (first === 'sync') return { page: 'sync' };
  if (first === 'import') return { page: 'import' };
  if (first === 'switchover') return { page: 'switchover' };
  if (first === 'account') return { page: 'account' };
  if (first === 'limits') return { page: 'limits' };
  if (first === 'breaks') return { page: 'breaks' };
  if (first === 'watchlist') return { page: 'watchlist' };
  if (first === 'market') return { page: 'market' };
  if (first === 'statistics') return { page: 'statistics' };
  if (first === 'agent-entries') return { page: 'agent-entries' };
  if (first === 'agent-keys') return { page: 'agent-keys' };
  if (first === 'plans' && id) return { page: 'plan', id: decodeURIComponent(id) };
  if (first === 'plans') return { page: 'plans' };
  if (first === 'review') return { page: 'review' };
  if (first === 'trades' && id) {
    const queue = new URLSearchParams(search).get('queue') === 'review';
    return queue
      ? { page: 'trade', id: decodeURIComponent(id), queue: true }
      : { page: 'trade', id: decodeURIComponent(id) };
  }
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
