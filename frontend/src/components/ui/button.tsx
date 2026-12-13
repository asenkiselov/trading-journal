import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

export function Button({ className, ...props }: ComponentProps<'button'>) {
  return (
    <button
      className={cn(
        'bg-foreground text-background rounded-md px-4 py-2 text-sm font-medium',
        'focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60',
        className,
      )}
      {...props}
    />
  );
}
