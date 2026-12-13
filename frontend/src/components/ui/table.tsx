import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

/** A wide table scrolls inside itself, so the page never scrolls sideways. */
export function Table({ className, label, ...props }: ComponentProps<'table'> & { label: string }) {
  return (
    <div className="overflow-x-auto" role="region" aria-label={label} tabIndex={0}>
      <table className={cn('w-full text-left text-sm', className)} {...props} />
    </div>
  );
}

export function Th({ className, ...props }: ComponentProps<'th'>) {
  return (
    <th
      scope="col"
      className={cn('border-b px-2 py-2 font-medium whitespace-nowrap', className)}
      {...props}
    />
  );
}

export function Td({ className, ...props }: ComponentProps<'td'>) {
  return (
    <td className={cn('border-b px-2 py-2 align-top whitespace-nowrap', className)} {...props} />
  );
}
