import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

const TONES = {
  none: '',
  gain: 'border-gain text-gain',
  loss: 'border-loss text-loss',
  open: 'border-open text-open',
};

export function Badge({
  className,
  tone = 'none',
  ...props
}: ComponentProps<'span'> & { tone?: keyof typeof TONES }) {
  return (
    <span
      className={cn(
        'inline-block rounded border px-1.5 py-0.5 text-[11px] font-semibold tracking-wide uppercase',
        TONES[tone],
        className,
      )}
      {...props}
    />
  );
}
