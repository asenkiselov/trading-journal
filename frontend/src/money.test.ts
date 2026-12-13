import { expect, test } from 'vitest';
import { money, sign } from './money';

test('thousands are separated by text handling, never by number conversion', () => {
  expect(money('5.00')).toBe('5.00');
  expect(money('999')).toBe('999');
  expect(money('1234.50')).toBe('1,234.50');
  expect(money('-1234567.05')).toBe('-1,234,567.05');
  expect(money('12345678901234567.89')).toBe('12,345,678,901,234,567.89');
  expect(money(null)).toBe('—');
});

test('the sign is read from the text, and zero is neither', () => {
  expect(sign('12.00')).toBe('gain');
  expect(sign('-0.50')).toBe('loss');
  expect(sign('0.00')).toBe('none');
  expect(sign('-0.00')).toBe('none');
  expect(sign(null)).toBe('none');
});
