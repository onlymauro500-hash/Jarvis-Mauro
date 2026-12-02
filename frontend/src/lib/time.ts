// Date/time presentation helpers (display only; all scheduling happens in the backend).

export function hourIn(tz: string, now: Date = new Date()): number {
  return Number(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hour12: false, timeZone: tz }).format(now)) % 24;
}

export function greeting(tz: string, now: Date = new Date()): string {
  const h = hourIn(tz, now);
  if (h >= 6 && h < 14) return "Buenos días";
  if (h >= 14 && h < 21) return "Buenas tardes";
  return "Buenas noches";
}

export function formatClock(tz: string, now: Date = new Date()): string {
  return new Intl.DateTimeFormat("es-ES", { hour: "2-digit", minute: "2-digit", timeZone: tz }).format(now);
}

export function formatLongDate(tz: string, now: Date = new Date()): string {
  const s = new Intl.DateTimeFormat("es-ES", { weekday: "long", day: "numeric", month: "long", timeZone: tz }).format(now);
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function formatWhen(iso: string, tz: string, now: Date = new Date()): string {
  const d = new Date(iso);
  const day = (x: Date) => new Intl.DateTimeFormat("en-CA", { timeZone: tz }).format(x); // YYYY-MM-DD
  const time = new Intl.DateTimeFormat("es-ES", { hour: "2-digit", minute: "2-digit", timeZone: tz }).format(d);
  const tomorrow = new Date(now.getTime() + 86400000);
  if (day(d) === day(now)) return `Hoy, ${time}`;
  if (day(d) === day(tomorrow)) return `Mañana, ${time}`;
  const date = new Intl.DateTimeFormat("es-ES", { weekday: "short", day: "numeric", month: "short", timeZone: tz }).format(d);
  return `${date}, ${time}`;
}

export function isOverdue(iso: string | null, now: Date = new Date()): boolean {
  return iso !== null && new Date(iso).getTime() < now.getTime();
}

/** `<input type="datetime-local">` value (browser local time) -> ISO string with offset. */
export function localInputToIso(value: string): string {
  return new Date(value).toISOString();
}
