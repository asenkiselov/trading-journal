import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

const TONES = {
  none: 'bg-gauge-track text-foreground',
  gain: 'bg-gain-soft text-gain',
  loss: 'bg-loss-soft text-loss',
  open: 'bg-warn-soft text-open',
  long: 'text-long',
  short: 'text-short',
};

export function Badge({
  className,
  tone = 'none',
  ...props
}: ComponentProps<'span'> & { tone?: keyof typeof TONES }) {
  return (
    <span
      className={cn(
        'inline-block rounded px-1.5 py-0.5 text-xs font-semibold',
        TONES[tone],
        className,
      )}
      {...props}
    />
  );
}
