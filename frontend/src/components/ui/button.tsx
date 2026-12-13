import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

export function Button({ className, ...props }: ComponentProps<'button'>) {
  return (
    <button
      className={cn(
        'bg-accent text-accent-foreground rounded-md px-3 py-1.5 text-sm font-medium',
        'focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60',
        className,
      )}
      {...props}
    />
  );
}
