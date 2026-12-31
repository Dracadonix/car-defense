export type Num = number | string | null | undefined;

export function toNumber(v: Num): number | null {
  if (v === null || v === undefined || v === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

/** Whole dollars by default. Cents show when asked, or when the amount has them. */
export function money(v: Num, opts: { cents?: boolean; empty?: string } = {}): string {
  const n = toNumber(v);
  if (n === null) return opts.empty ?? "Unknown";
  const digits = opts.cents ? 2 : 0;
  return n.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function signedMoney(v: Num, opts: { cents?: boolean } = {}): string {
  const n = toNumber(v);
  if (n === null) return "Unknown";
  return n > 0 ? `+${money(n, opts)}` : money(n, opts);
}

export function integer(v: Num, empty = "Unknown"): string {
  const n = toNumber(v);
  return n === null ? empty : Math.round(n).toLocaleString("en-US");
}

export function date(v: string | null | undefined, withTime = false): string {
  if (!v) return "Unknown";
  return new Date(v).toLocaleString("en-US", withTime ? { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" } : { month: "short", day: "numeric", year: "numeric" });
}

/** "bounded_autonomy" to "Bounded autonomy". */
export function sentence(code: string | null | undefined): string {
  if (!code) return "Unknown";
  const s = code.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export const cx = (...parts: (string | false | null | undefined)[]): string => parts.filter(Boolean).join(" ");
