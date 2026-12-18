import { expect, test } from 'vitest';
import { easternTime, toInstant } from './easternTime';
import { addDecimals, percent, shown } from './format';

test('figures are shown as received, and a dash when there is none', () => {
  expect(shown('18.00')).toBe('18.00');
  expect(shown(null)).toBe('—');
  expect(shown(0)).toBe('0');
});

test('a ratio becomes a percentage without rounding errors', () => {
  expect(percent('0.04')).toBe('4%');
  expect(percent('-0.1234')).toBe('-12.34%');
  expect(percent('1.5')).toBe('150%');
  expect(percent('0.0007')).toBe('0.07%');
  expect(percent(null)).toBe('—');
});

test('instants are shown in US Eastern', () => {
  expect(easternTime('2024-01-04T15:00:00+00:00')).toBe('2024-01-04 10:00 ET');
  expect(easternTime('2024-07-04T15:00:00+00:00')).toBe('2024-07-04 11:00 ET');
});

test('a typed US Eastern time becomes the right instant in winter and summer', () => {
  expect(toInstant('2024-01-04T10:00')).toBe('2024-01-04T15:00:00.000Z');
  expect(toInstant('2024-07-04T10:00')).toBe('2024-07-04T14:00:00.000Z');
  expect(toInstant('2024-03-10T09:30')).toBe('2024-03-10T13:30:00.000Z'); // the day clocks change
  expect(toInstant('2024-11-03T09:30')).toBe('2024-11-03T14:30:00.000Z');
  expect(toInstant('not a time')).toBeNull();
});

test('a year that cannot be right is not a time', () => {
  expect(toInstant('0024-03-04T10:00')).toBeNull();
});

test('decimal sums are exact (TRD-P1-001 previews)', () => {
  expect(addDecimals(['0.1', '0.2'])).toBe('0.3');
  expect(addDecimals(['15', '-0.0001'])).toBe('14.9999');
  expect(addDecimals(['-5', '2'])).toBe('-3');
  expect(addDecimals([])).toBe('0');
});
