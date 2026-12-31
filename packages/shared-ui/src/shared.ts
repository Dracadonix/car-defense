import { cx } from "./format";

// Plain helpers with no client directive, so server-rendered pages can call them too.
export type ButtonVariant = "primary" | "secondary" | "quiet" | "danger";
const base = "inline-flex min-h-10 items-center justify-center gap-2 rounded-md px-4 text-[0.95rem] font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-55";
const variants: Record<ButtonVariant, string> = {
  primary: "bg-accent-fill text-white hover:bg-accent-fill-hover",
  secondary: "border border-line-strong bg-surface text-ink hover:bg-raised",
  quiet: "text-accent hover:bg-accent-soft px-3",
  danger: "border border-bad text-bad hover:bg-bad-soft",
};
export const buttonClass = (variant: ButtonVariant = "primary", extra?: string) => cx(base, variants[variant], extra);

const classes: Record<string, string> = {
  legally_required: "Usually required by law", manufacturer_required: "Set by the manufacturer", dealer_imposed: "Set by the dealer", optional_product: "Optional product", negotiable_product: "Negotiable", unverified: "Unverified charge",
};
export const chargeClass = (c: string | null | undefined): string | null => (c ? classes[c] ?? null : null);

