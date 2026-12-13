import { money, sign } from './money';

const COLOURS = { gain: 'text-gain', loss: 'text-loss', none: '' };

/** A gain or loss: coloured, and keeping its sign so colour is never the only signal. */
export function Amount({ value, text = money(value) }: { value: string | null; text?: string }) {
  return <span className={COLOURS[sign(value)]}>{text}</span>;
}
