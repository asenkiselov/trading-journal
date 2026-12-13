/** A price or share count as the server takes it: up to eight decimals, above zero. */
export const isPrice = (text: string) => /^\d{1,9}(\.\d{1,8})?$/.test(text) && /[1-9]/.test(text);

/** A commission: may be zero, or negative for a rebate. */
export const isAmount = (text: string) => /^-?\d{1,9}(\.\d{1,8})?$/.test(text);
