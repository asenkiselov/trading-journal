export const COUNTS: Record<string, string> = {
  newFills: 'new executions',
  changedFills: 'changed executions',
  cancelledFills: 'cancelled executions',
  restoredFills: 'restored executions',
  cashItems: 'cash items',
  removedCash: 'removed cash items',
  borrowFees: 'borrow fees',
};

/** "3 new executions, 1 cash item"-style text of the counts that are not zero; '' if none. */
export function countsText(counts: Record<string, number> | null) {
  return Object.entries(counts ?? {})
    .filter(([, count]) => count)
    .map(([name, count]) => `${count} ${COUNTS[name] ?? name}`)
    .join(', ');
}
