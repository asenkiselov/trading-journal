import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

/** A row of views over one list: the open one has an ink rule under it. */
export function Tabs({ className, ...props }: ComponentProps<'div'> & { 'aria-label': string }) {
  return (
    <div role="group" className={cn('flex flex-wrap gap-x-1 border-b', className)} {...props} />
  );
}

export function Tab({
  className,
  selected,
  ...props
}: ComponentProps<'button'> & { selected: boolean }) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      className={cn(
        '-mb-px border-b-2 px-3 py-2 text-sm font-medium',
        'focus-visible:outline-accent focus-visible:outline-2 focus-visible:outline-offset-2',
        selected
          ? 'border-accent text-foreground font-semibold'
          : 'text-muted-foreground hover:text-foreground border-transparent',
        className,
      )}
      {...props}
    />
  );
}
