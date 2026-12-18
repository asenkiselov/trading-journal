/**
 * Stored Markdown shown as text and structure only (API-P0-013, spec 7 property 6).
 * Raw HTML is skipped, images are named instead of loaded, and only https links can be
 * followed, in a new tab. Nothing here sets HTML directly.
 */
import type { ComponentPropsWithoutRef } from 'react';
import Markdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';

function safeHref(href: string | undefined) {
  if (!href) return null;
  try {
    const url = new URL(href);
    return url.protocol === 'https:' ? url.href : null;
  } catch {
    return null;
  }
}

function Link({ href, children }: ComponentPropsWithoutRef<'a'>) {
  const safe = safeHref(href);
  if (!safe) return <span>{children}</span>;
  return (
    <a href={safe} target="_blank" rel="noopener noreferrer" className="underline">
      {children} <span className="text-muted-foreground">({new URL(safe).host})</span>
    </a>
  );
}

const components: Components = {
  a: ({ href, children }) => <Link href={href}>{children}</Link>,
  img: ({ alt }) => <span className="text-muted-foreground">[image: {alt || 'no name'}]</span>,
  table: ({ children }) => (
    <div className="max-w-full overflow-x-auto">
      <table className="min-w-max border-collapse text-sm">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border px-2 py-1 text-left font-semibold">{children}</th>,
  td: ({ children }) => <td className="border px-2 py-1">{children}</td>,
  // below the panel's own heading, whatever level the author chose
  h1: ({ children }) => <h3 className="mt-3 text-lg font-semibold">{children}</h3>,
  h2: ({ children }) => <h4 className="mt-3 text-base font-semibold">{children}</h4>,
  h3: ({ children }) => <h5 className="mt-2 font-semibold">{children}</h5>,
  h4: ({ children }) => <h6 className="mt-2 font-semibold">{children}</h6>,
  h5: ({ children }) => <h6 className="mt-2 font-semibold">{children}</h6>,
  h6: ({ children }) => <h6 className="mt-2 font-semibold">{children}</h6>,
  ul: ({ children }) => <ul className="ml-5 list-disc">{children}</ul>,
  ol: ({ children }) => <ol className="ml-5 list-decimal">{children}</ol>,
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 pl-3 text-muted-foreground">{children}</blockquote>
  ),
  pre: ({ children }) => <pre className="overflow-x-auto rounded bg-muted p-2">{children}</pre>,
};

export default function MarkdownBody({ text }: { text: string }) {
  return (
    <div className="space-y-2 break-words">
      <Markdown remarkPlugins={[remarkGfm]} components={components} skipHtml>
        {text}
      </Markdown>
    </div>
  );
}
