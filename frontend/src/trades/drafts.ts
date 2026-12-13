/**
 * Unsaved edits by trade, held in memory only, so that signing in again after an expired session
 * does not lose them. Cleared on signing out.
 */
export interface Edits {
  setupId?: string;
  noPlan?: boolean;
  notes?: string;
}

const drafts = new Map<string, Edits>();

export const draftOf = (tradeId: string): Edits => drafts.get(tradeId) ?? {};
export const keepDraft = (tradeId: string, edits: Edits) => {
  if (Object.keys(edits).length) drafts.set(tradeId, edits);
  else drafts.delete(tradeId);
};
export const clearDrafts = () => drafts.clear();

/** Only what differs from the stored values counts as unsaved. */
export function unsaved(edits: Edits, stored: Required<Edits>): Edits {
  const left = { ...edits };
  for (const name of Object.keys(left) as (keyof Edits)[])
    if (left[name] === stored[name]) delete left[name];
  return left;
}
