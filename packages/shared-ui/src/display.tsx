"use client";
import { AlertTriangle, CheckCircle2, CircleHelp, Info, Loader2, OctagonAlert, X } from "lucide-react";
import { useEffect, useId, useRef, type ReactNode } from "react";
import { cx } from "./format";

export type Tone = "neutral" | "accent" | "good" | "warn" | "bad";
const tones: Record<Tone, string> = {
  neutral: "border-line-strong text-muted",
  accent: "border-accent text-accent",
  good: "border-good text-good",
  warn: "border-warn text-warn",
  bad: "border-bad text-bad",
};

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return <span title={title} className={cx("inline-flex items-center rounded-sm border px-1.5 text-xs leading-5 font-medium whitespace-nowrap", tones[tone])}>{children}</span>;
}

const alertIcon = { neutral: Info, accent: Info, good: CheckCircle2, warn: AlertTriangle, bad: OctagonAlert };
const alertBg: Record<Tone, string> = { neutral: "bg-raised", accent: "bg-accent-soft", good: "bg-good-soft", warn: "bg-warn-soft", bad: "bg-bad-soft" };
const iconColor: Record<Tone, string> = { neutral: "text-muted", accent: "text-accent", good: "text-good", warn: "text-warn", bad: "text-bad" };

export function Alert({ tone = "neutral", title, children, action, live }: { tone?: Tone; title?: string; children?: ReactNode; action?: ReactNode; live?: boolean }) {
  const Icon = alertIcon[tone];
  return (
    <div role={live ? (tone === "bad" ? "alert" : "status") : undefined} className={cx("flex items-start gap-3 rounded-md p-3", alertBg[tone])}>
      <Icon aria-hidden className={cx("mt-0.5 size-5 shrink-0", iconColor[tone])} />
      <div className="min-w-0 flex-1">
        {title && <p className="font-medium">{title}</p>}
        {children && <div className="text-[0.95rem]">{children}</div>}
        {action && <div className="mt-2">{action}</div>}
      </div>
    </div>
  );
}

export function Panel({ title, actions, children, className, flush, id }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; flush?: boolean; id?: string }) {
  const auto = useId();
  return (
    <section id={id} aria-labelledby={title ? auto : undefined} className={cx("min-w-0 rounded-lg border border-line bg-surface", className)}>
      {title && (
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line px-4 py-3">
          <h2 id={auto} className="text-lg">{title}</h2>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={flush ? "" : "p-4"}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, intro, actions }: { title: string; intro?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-3xl">{title}</h1>
        {intro && <div className="mt-1 max-w-[68ch] text-muted">{intro}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

export function Stat({ label, value, note, tone }: { label: string; value: ReactNode; note?: ReactNode; tone?: Tone }) {
  return (
    <div className="min-w-0">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className={cx("font-head text-2xl leading-tight font-semibold", tone && tone !== "neutral" && iconColor[tone])}>{value}</dd>
      {note && <dd className="text-sm text-muted">{note}</dd>}
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="px-4 py-8 text-center">
      <p className="font-head text-lg font-semibold">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-[52ch] text-muted">{children}</div>}
      {action && <div className="mt-4 flex justify-center gap-2">{action}</div>}
    </div>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return <p role="status" className="flex items-center gap-2 p-4 text-muted"><Loader2 aria-hidden className="size-4 animate-spin" />{label}</p>;
}

export interface Column<T> { key: string; header: string; cell: (row: T) => ReactNode; align?: "right"; rowHeader?: boolean }

/** Scrolls inside its own box on narrow screens, so the page never scrolls sideways. */
export function DataTable<T>({ caption, columns, rows, rowKey, showCaption }: { caption: string; columns: Column<T>[]; rows: T[]; rowKey: (row: T, i: number) => string; showCaption?: boolean }) {
  return (
    <div className="overflow-x-auto" role="region" aria-label={caption} tabIndex={0}>
      <table className="w-full border-collapse text-[0.95rem]">
        <caption className={showCaption ? "px-4 py-2 text-left text-sm text-muted" : "sr-only"}>{caption}</caption>
        <thead>
          <tr className="border-b border-line-strong text-left text-sm text-muted">
            {columns.map((c) => <th key={c.key} scope="col" className={cx("px-4 py-2 font-medium whitespace-nowrap", c.align === "right" && "text-right")}>{c.header}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={rowKey(r, i)} className="border-b border-line last:border-0">
              {columns.map((c) => c.rowHeader
                ? <th key={c.key} scope="row" className="px-4 py-2.5 text-left font-medium">{c.cell(r)}</th>
                : <td key={c.key} className={cx("px-4 py-2.5 align-top", c.align === "right" && "num text-right whitespace-nowrap")}>{c.cell(r)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Dialog({ open, onClose, title, children, footer, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} aria-labelledby={id} onClose={onClose} className={cx("m-auto max-h-[90dvh] w-[calc(100vw-2rem)] rounded-lg border border-line-strong bg-surface p-0 text-ink", wide ? "max-w-3xl" : "max-w-xl")}>
      {open && (
        <div className="flex max-h-[90dvh] flex-col">
          <div className="flex items-center justify-between gap-4 border-b border-line px-4 py-3">
            <h2 id={id} className="text-xl">{title}</h2>
            <button type="button" onClick={onClose} aria-label="Close" className="rounded-md p-2 hover:bg-raised"><X aria-hidden className="size-5" /></button>
          </div>
          <div className="overflow-y-auto p-4">{children}</div>
          {footer && <div className="flex flex-wrap justify-end gap-2 border-t border-line px-4 py-3">{footer}</div>}
        </div>
      )}
    </dialog>
  );
}

export type Level = "verified" | "provider_reported" | "dealer_advertised" | "ai_estimated" | "user_entered" | "unknown";
const levels: Record<Level, { label: string; tone: Tone; text: string }> = {
  verified: { label: "Verified", tone: "good", text: "Confirmed against an official record" },
  provider_reported: { label: "Provider", tone: "accent", text: "Reported by a data provider" },
  dealer_advertised: { label: "Dealer", tone: "neutral", text: "Advertised by the dealer, not checked" },
  ai_estimated: { label: "Estimate", tone: "warn", text: "An estimate, not a fact" },
  user_entered: { label: "You", tone: "neutral", text: "Entered by you" },
  unknown: { label: "Unknown", tone: "neutral", text: "No source has this" },
};
/** Says who vouches for a value. */
export function SourceTag({ level }: { level: string | undefined }) {
  const l = levels[(level ?? "unknown") as Level] ?? levels.unknown;
  return <Badge tone={l.tone} title={l.text}>{l.label}</Badge>;
}

export const DemoTag = ({ children = "Demo" }: { children?: ReactNode }) => <Badge tone="warn" title="Invented for demonstration. Not a real car, dealership or offer.">{children}</Badge>;

export interface Finding { code: string; severity: string; title: string; explanation: string; evidence: ({ quote: string; page?: number | null; section?: string | null } | string)[]; charge_class?: string | null; impact?: string | null; question?: string | null; uncertain?: boolean }
const severity: Record<string, { tone: Tone; label: string; Icon: typeof Info }> = {
  high: { tone: "bad", label: "Important", Icon: OctagonAlert },
  medium: { tone: "warn", label: "Check", Icon: AlertTriangle },
  low: { tone: "neutral", label: "Note", Icon: Info },
  info: { tone: "neutral", label: "Note", Icon: Info },
};
const classes: Record<string, string> = {
  legally_required: "Usually required by law", manufacturer_required: "Set by the manufacturer", dealer_imposed: "Set by the dealer", optional_product: "Optional product", negotiable_product: "Negotiable", unverified: "Unverified charge",
};
export const chargeClass = (c: string | null | undefined): string | null => (c ? classes[c] ?? null : null);

/** A warning always shows its reason and the words it is based on. */
export function FindingList({ findings }: { findings: Finding[] }) {
  return (
    <ul className="divide-y divide-line">
      {findings.map((f, i) => {
        const s = severity[f.severity] ?? severity.info!;
        return (
          <li key={`${f.code}-${i}`} className="flex gap-3 py-4 first:pt-0 last:pb-0">
            <s.Icon aria-hidden className={cx("mt-0.5 size-5 shrink-0", iconColor[s.tone])} />
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="font-medium"><span className="sr-only">{s.label}: </span>{f.title}</span>
                {chargeClass(f.charge_class) && <span className="text-sm text-muted">{chargeClass(f.charge_class)}</span>}
                {f.uncertain && <span className="text-sm text-warn">Sources disagree</span>}
              </p>
              <p className="mt-1">{f.explanation}</p>
              {f.evidence.map((e, j) => {
                const q = typeof e === "string" ? { quote: e } : e;
                return (
                  <blockquote key={j} className="mt-2 border-l-2 border-line-strong pl-3 text-[0.95rem] break-words text-muted">
                    {q.quote}
                    {"page" in q && q.page ? <cite className="ml-2 text-sm not-italic">Page {q.page}{q.section ? `, ${q.section}` : ""}</cite> : null}
                  </blockquote>
                );
              })}
              {f.question && <p className="mt-2"><span className="text-muted">Ask: </span>{f.question}</p>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
