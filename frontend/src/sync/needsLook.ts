import type { Status } from '@/types';

export function needsLook({ lastError, warnings }: Status) {
  const { token, ...lists } = warnings;
  return !!lastError || !!token || Object.values(lists).some((list) => list.length > 0);
}
