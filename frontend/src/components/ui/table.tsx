import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

/** A wide or long table scrolls inside itself, so the page never scrolls sideways. */
export function Table({ className, label, ...props }: ComponentProps<'table'> & { label: string }) {
  return (
    <div
      className="bg-card max-h-[75vh] overflow-auto rounded-lg border"
      role="region"
      aria-label={label}
      tabIndex={0}
    >
      <table className={cn('w-full text-left text-[13px] tabular-nums', className)} {...props} />
    </div>
  );
}

export function Th({ className, ...props }: ComponentProps<'th'>) {
  return (
    <th
      scope="col"
      className={cn(
        'bg-card text-muted-foreground sticky top-0 border-b px-2 py-2 text-[11px] font-semibold tracking-wide whitespace-nowrap uppercase',
        className,
      )}
      {...props}
    />
  );
}

export function Td({ className, ...props }: ComponentProps<'td'>) {
  return (
    <td
      className={cn('border-b px-2 py-1.5 align-middle whitespace-nowrap', className)}
      {...props}
    />
  );
}
