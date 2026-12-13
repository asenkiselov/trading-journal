/**
 * Unsaved edits by trade, held in memory only, so that signing in again after an expired session
 * does not lose them. Cleared on signing out.
 */
export interface Edits {
  setupId?: string;
  noPlan?: boolean;
  notes?: string;
  exitReasonId?: string;
  mistakeTagIds?: string[];
  lesson?: string;
}

const drafts = new Map<string, Edits>();

export const draftOf = (tradeId: string): Edits => drafts.get(tradeId) ?? {};
export const keepDraft = (tradeId: string, edits: Edits) => {
  if (Object.keys(edits).length) drafts.set(tradeId, edits);
  else drafts.delete(tradeId);
};
export const clearDrafts = () => drafts.clear();

/** Lists are compared as sets: the order of ticking means nothing. */
export function same(a: unknown, b: unknown) {
  if (Array.isArray(a) && Array.isArray(b))
    return a.length === b.length && a.every((item) => b.includes(item));
  return a === b;
}

/** Only what differs from the stored values counts as unsaved. */
export function unsaved(edits: Edits, stored: Edits): Edits {
  const left = { ...edits };
  for (const name of Object.keys(left) as (keyof Edits)[])
    if (same(left[name], stored[name])) delete left[name];
  return left;
}
