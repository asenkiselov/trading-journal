/** A price as the server takes it: digits with up to eight decimals, above zero. */
export const isPrice = (text: string) => /^\d{1,9}(\.\d{1,8})?$/.test(text) && /[1-9]/.test(text);
