import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

/** primary: the screen's main action, in ink; secondary: any other action, outlined;
 * quiet: small moves such as paging, as plain text */
const VARIANTS = {
  primary: 'bg-accent text-accent-foreground hover:bg-accent/90',
  secondary: 'bg-card text-foreground border-input hover:bg-background border',
  quiet: 'text-foreground underline-offset-2 hover:underline',
};

export function Button({
  className,
  variant = 'primary',
  ...props
}: ComponentProps<'button'> & { variant?: keyof typeof VARIANTS }) {
  return (
    <button
      className={cn(
        'rounded-md px-3 py-1.5 text-sm font-medium',
        'focus-visible:outline-accent focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60',
        VARIANTS[variant],
        className,
      )}
      {...props}
    />
  );
}
