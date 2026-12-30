"use client";
import { Loader2 } from "lucide-react";
import { useId, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type Ref, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { cx } from "./format";

type Variant = "primary" | "secondary" | "quiet" | "danger";
const base = "inline-flex min-h-10 items-center justify-center gap-2 rounded-md px-4 text-[0.95rem] font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-55";
const variants: Record<Variant, string> = {
  primary: "bg-accent-fill text-white hover:bg-accent-fill-hover",
  secondary: "border border-line-strong bg-surface text-ink hover:bg-raised",
  quiet: "text-accent hover:bg-accent-soft px-3",
  danger: "border border-bad text-bad hover:bg-bad-soft",
};
export const buttonClass = (variant: Variant = "primary", extra?: string) => cx(base, variants[variant], extra);

export function Button({ variant = "primary", busy, className, children, type = "button", disabled, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; busy?: boolean }) {
  return (
    <button type={type} className={buttonClass(variant, className)} disabled={disabled || busy} aria-busy={busy || undefined} {...rest}>
      {busy && <Loader2 aria-hidden className="size-4 animate-spin" />}
      {children}
    </button>
  );
}

const field = "w-full min-h-10 rounded-md border border-line-strong bg-surface px-3 text-ink placeholder:text-muted aria-invalid:border-bad disabled:opacity-60";

interface Wrap { label: string; hint?: ReactNode; error?: string | null; hideLabel?: boolean; className?: string }

function useField({ label, hint, error, hideLabel, className }: Wrap, id: string, control: ReactNode) {
  return (
    <div className={cx("min-w-0", className)}>
      <label htmlFor={id} className={cx("mb-1 block text-sm font-medium", hideLabel && "sr-only")}>{label}</label>
      {control}
      {hint && <p id={`${id}-hint`} className="mt-1 text-sm text-muted">{hint}</p>}
      {error && <p id={`${id}-error`} className="mt-1 text-sm text-bad">{error}</p>}
    </div>
  );
}
const describe = (id: string, p: Wrap) => cx(p.hint ? `${id}-hint` : "", p.error ? `${id}-error` : "") || undefined;

export function TextField({ label, hint, error, hideLabel, className, prefix, ref, ...rest }: Wrap & Omit<InputHTMLAttributes<HTMLInputElement>, "prefix"> & { prefix?: string; ref?: Ref<HTMLInputElement> }) {
  const auto = useId();
  const id = rest.id ?? auto;
  const wrap = { label, hint, error, hideLabel, className };
  return useField(wrap, id, (
    <div className="relative">
      {prefix && <span aria-hidden className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-muted">{prefix}</span>}
      <input {...rest} ref={ref} id={id} aria-invalid={error ? true : undefined} aria-describedby={describe(id, wrap)} className={cx(field, prefix && "pl-7", (prefix || rest.inputMode === "decimal" || rest.inputMode === "numeric") && "num")} />
    </div>
  ));
}

export const MoneyField = (p: Omit<Parameters<typeof TextField>[0], "prefix" | "inputMode">) => <TextField autoComplete="off" pattern="-?[0-9,]*\.?[0-9]{0,2}" title="An amount in dollars, such as 1,250 or 1250.50" {...p} prefix="$" inputMode="decimal" />;

export function SelectField({ label, hint, error, hideLabel, className, children, ...rest }: Wrap & SelectHTMLAttributes<HTMLSelectElement>) {
  const auto = useId();
  const id = rest.id ?? auto;
  const wrap = { label, hint, error, hideLabel, className };
  return useField(wrap, id, <select {...rest} id={id} aria-invalid={error ? true : undefined} aria-describedby={describe(id, wrap)} className={field}>{children}</select>);
}

export function TextArea({ label, hint, error, hideLabel, className, ...rest }: Wrap & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const auto = useId();
  const id = rest.id ?? auto;
  const wrap = { label, hint, error, hideLabel, className };
  return useField(wrap, id, <textarea rows={4} {...rest} id={id} aria-invalid={error ? true : undefined} aria-describedby={describe(id, wrap)} className={cx(field, "py-2 leading-normal")} />);
}

export function Checkbox({ label, hint, className, ...rest }: { label: ReactNode; hint?: ReactNode } & Omit<InputHTMLAttributes<HTMLInputElement>, "type">) {
  const id = useId();
  return (
    <div className={cx("flex items-start gap-3", className)}>
      <input {...rest} type="checkbox" id={id} aria-describedby={hint ? `${id}-hint` : undefined} className="mt-0.5 size-5 shrink-0 accent-accent-fill" />
      <div>
        <label htmlFor={id}>{label}</label>
        {hint && <p id={`${id}-hint`} className="text-sm text-muted">{hint}</p>}
      </div>
    </div>
  );
}

export function RadioCards<T extends string>({ legend, name, value, onChange, options }: { legend: string; name: string; value: T; onChange: (v: T) => void; options: { value: T; label: string; text: string; disabled?: boolean; note?: string }[] }) {
  return (
    <fieldset>
      <legend className="mb-2 text-sm font-medium">{legend}</legend>
      <div className="divide-y divide-line rounded-md border border-line-strong">
        {options.map((o) => (
          <label key={o.value} className={cx("flex cursor-pointer items-start gap-3 p-3 has-checked:bg-accent-soft", o.disabled && "cursor-not-allowed opacity-60")}>
            <input type="radio" name={name} value={o.value} checked={value === o.value} disabled={o.disabled} onChange={() => onChange(o.value)} className="mt-1 size-4 shrink-0 accent-accent-fill" />
            <span>
              <span className="block font-medium">{o.label}</span>
              <span className="block text-sm text-muted">{o.text}</span>
              {o.note && <span className="block text-sm text-warn">{o.note}</span>}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
