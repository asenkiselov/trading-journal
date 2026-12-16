import { render } from '@testing-library/react';
import { expect, test } from 'vitest';
import { SafeMarkdown } from './SafeMarkdown';

function shown(text: string) {
  return render(<SafeMarkdown text={text} />).container;
}

test('headings, emphasis, lists, quotes, code and tables are drawn', () => {
  const box = shown(
    '## Седмица\n\n**bold** _em_ ~~old~~\n\n- one\n- two\n\n> quote\n\n`code`\n\n---\n\n| a | b |\n|---|---|\n| 1 | 2 |',
  );
  expect(box.querySelector('h4')?.textContent).toBe('Седмица');
  expect(box.querySelector('strong')?.textContent).toBe('bold');
  expect(box.querySelector('del')?.textContent).toBe('old');
  expect(box.querySelectorAll('li')).toHaveLength(2);
  expect(box.querySelector('blockquote')).not.toBeNull();
  expect(box.querySelector('code')?.textContent).toBe('code');
  expect(box.querySelector('hr')).not.toBeNull();
  const table = box.querySelector('table');
  expect(table?.querySelectorAll('td')).toHaveLength(2);
  // a wide table scrolls by itself, not the page
  expect(table?.parentElement?.className).toContain('overflow-x-auto');
});

const RUNS_OR_LOADS = 'script, img, iframe, object, embed, video, audio, svg, style, link, form';

test.each([
  '<script>alert(1)</script>',
  '<img src=x onerror="alert(1)">',
  '<iframe src="https://x.test"></iframe>',
  '![chart](https://x.test/a.png)',
  '![chart](data:image/png;base64,AAAA)',
  '<svg onload="alert(1)"></svg>',
  '<style>body{display:none}</style>',
  '<a href="javascript:alert(1)">x</a>',
])('%s runs nothing and loads nothing', (text) => {
  const box = shown(text);
  expect(box.querySelectorAll(RUNS_OR_LOADS)).toHaveLength(0);
  expect(box.innerHTML).not.toMatch(/on(error|load)=/i);
});

test('an image is named, not loaded', () => {
  expect(shown('![made-up chart](https://x.test/a.png)').textContent).toContain(
    '[image: made-up chart]',
  );
});

test.each(['javascript:alert(1)', 'data:text/html,hi', 'http://x.test/', 'vbscript:x', '/local'])(
  'a %s link is plain text with its address',
  (href) => {
    const box = shown(`[click](${href})`);
    expect(box.querySelector('a')).toBeNull();
    expect(box.textContent).toContain('click');
  },
);

test('an https link opens in a new tab without the opener or referrer', () => {
  const link = shown('[source](https://example.com/a)').querySelector('a');
  expect(link?.getAttribute('href')).toBe('https://example.com/a');
  expect(link?.getAttribute('target')).toBe('_blank');
  expect(link?.getAttribute('rel')).toBe('noopener noreferrer');
  expect(link?.textContent).toContain('example.com');
});
