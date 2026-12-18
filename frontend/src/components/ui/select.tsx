import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

/** The browser's own list: it works with the keyboard and screen readers as it is. */
export function Select({ className, ...props }: ComponentProps<'select'>) {
  return (
    <select
      className={cn(
        'bg-card text-card-foreground border-input w-full rounded-md border px-2 py-1.5 text-sm',
        'focus-visible:outline-accent focus-visible:outline-2 focus-visible:outline-offset-2',
        className,
      )}
      {...props}
    />
  );
}
