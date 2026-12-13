import * as Radix from '@radix-ui/react-dialog';
import { type ReactNode, useState } from 'react';

/** A pop-up that keeps the keyboard inside it and gives focus back when closed. */
export function Dialog({
  open,
  onClose,
  title,
  children,
  testId,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  testId: string;
}) {
  // whatever had the keyboard when the pop-up appeared gets it back
  const [opener] = useState(() => document.activeElement as HTMLElement | null);

  return (
    <Radix.Root open={open} onOpenChange={(next) => !next && onClose()}>
      <Radix.Portal>
        <Radix.Overlay className="fixed inset-0 bg-black/50" />
        <Radix.Content
          data-testid={testId}
          aria-describedby={undefined}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            opener?.focus();
          }}
          className="bg-card text-card-foreground fixed top-1/2 left-1/2 max-h-[90vh] w-[min(92vw,26rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-lg border p-6 shadow-lg"
        >
          <Radix.Title className="mb-4 text-lg font-semibold">{title}</Radix.Title>
          {children}
        </Radix.Content>
      </Radix.Portal>
    </Radix.Root>
  );
}
