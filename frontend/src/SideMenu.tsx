/** The way between screens: down the side, or across the top on a narrow window. */

const PAGES = [
  { page: 'trades', href: '#/trades', label: 'Trades' },
  { page: 'account', href: '#/account', label: 'Account' },
  { page: 'limits', href: '#/limits', label: 'Limits' },
  { page: 'lists', href: '#/lists', label: 'Lists' },
  { page: 'sync', href: '#/sync', label: 'Sync' },
  { page: 'import', href: '#/import', label: 'Import' },
] as const;

export function SideMenu({ current }: { current: (typeof PAGES)[number]['page'] }) {
  return (
    <nav aria-label="Main" className="flex flex-wrap gap-1 md:w-40 md:shrink-0 md:flex-col">
      {PAGES.map((item) => (
        <a
          key={item.page}
          href={item.href}
          data-testid={`nav-${item.page}`}
          aria-current={current === item.page ? 'page' : undefined}
          className="aria-[current=page]:bg-card aria-[current=page]:border-accent rounded-md border border-transparent px-3 py-2 text-sm aria-[current=page]:font-semibold"
        >
          {item.label}
        </a>
      ))}
    </nav>
  );
}
