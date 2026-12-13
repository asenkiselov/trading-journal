/** The journal's clock is US Eastern, whatever the Mac is set to. */

const parts = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York',
  hourCycle: 'h23',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
});

/** "YYYY-MM-DDTHH:MM" in US Eastern, as a date and time box holds it. */
export function wallClock(instant: Date) {
  const found = Object.fromEntries(parts.formatToParts(instant).map((p) => [p.type, p.value]));
  return `${found.year}-${found.month}-${found.day}T${found.hour}:${found.minute}`;
}

export function easternTime(instant: string) {
  return `${wallClock(new Date(instant)).replace('T', ' ')} ET`;
}

/** The instant a "YYYY-MM-DDTHH:MM" US Eastern time names, or null if it is not a time. */
export function toInstant(local: string) {
  // Date.parse guesses at almost any text, so the shape is checked first
  if (!/^(19|20)\d{2}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(local)) return null;
  const asIfUtc = Date.parse(`${local}:00Z`);
  if (Number.isNaN(asIfUtc)) return null;
  // how far Eastern is behind UTC at that moment; asked twice for days when clocks change
  const behind = (at: number) => at - Date.parse(`${wallClock(new Date(at))}:00Z`);
  const guess = asIfUtc + behind(asIfUtc);
  return new Date(asIfUtc + behind(guess)).toISOString();
}
