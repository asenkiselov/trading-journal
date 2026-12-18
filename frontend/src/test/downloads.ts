import { vi } from 'vitest';

/** Catches what a download button saves: the file name and its text. */
export function downloads() {
  const saved: { name: string; text: Promise<string>; revokedAtClick: boolean; inPage: boolean }[] =
    [];
  let revoked = false;
  let blob: Blob | undefined;
  vi.stubGlobal('URL', {
    ...URL,
    createObjectURL: (made: Blob) => {
      blob = made;
      return 'blob:made-up';
    },
    revokeObjectURL: () => {
      revoked = true;
    },
  });
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    saved.push({
      name: this.download,
      text: blob!.text(),
      revokedAtClick: revoked,
      inPage: document.body.contains(this),
    });
  });
  return Object.assign(saved, { revoked: () => revoked });
}

/** A saved CSV's lines, without the byte order mark. */
export const csvLines = async (saved: { text: Promise<string> }) =>
  (await saved.text).replace('\uFEFF', '').split('\r\n');
