/** Stored Markdown, shown safely by MarkdownBody, which is loaded only when research is shown: the
 * Markdown libraries are a large part of the app and most screens never need them. */
import { lazy, Suspense } from 'react';

const MarkdownBody = lazy(() => import('./MarkdownBody'));

export function SafeMarkdown({ text }: { text: string }) {
  return (
    <Suspense fallback={<p className="text-muted-foreground text-sm">Loading…</p>}>
      <MarkdownBody text={text} />
    </Suspense>
  );
}
