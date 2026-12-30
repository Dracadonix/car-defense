"use client";
import { Alert, buttonClass, DemoTag, Loading, SelectField } from "@dealerdefense/shared-ui";
import type { Listing } from "@dealerdefense/shared-types";
import Link from "next/link";
import type { ReactNode } from "react";
import type { ApiError } from "@/lib/api";
import { STATES } from "@/lib/states";

export function ErrorNote({ error }: { error: string | null | undefined }) {
  return error ? <Alert tone="bad" live>{error}</Alert> : null;
}

export function UpgradeHint({ error }: { error: ApiError }) {
  return <Alert tone="warn" live action={<Link className="link" href="/account">Compare plans</Link>}>{error.message}</Alert>;
}

/** Loading, failure and data in one place, so no page forgets one. */
export function Load<T>({ state, children, label }: { state: { data?: T; error?: ApiError; isLoading: boolean; mutate: () => unknown }; children: (data: T) => ReactNode; label?: string }) {
  if (state.data !== undefined) return <>{children(state.data)}</>;
  if (state.error) {
    if (state.error.code === "plan_limit") return <UpgradeHint error={state.error} />;
    return <Alert tone="bad" live title={state.error.status === 404 ? "This does not exist, or it is not yours" : "This could not be loaded"} action={state.error.status === 404 ? undefined : <button type="button" className={buttonClass("secondary")} onClick={() => state.mutate()}>Try again</button>}>{state.error.status === 404 ? null : state.error.message}</Alert>;
  }
  return <Loading label={label} />;
}

export function StateSelect(p: { name?: string; defaultValue?: string | null; label?: string; hint?: string; className?: string; value?: string; onChange?: (v: string) => void }) {
  const { onChange, defaultValue, label = "State", ...rest } = p;
  return (
    <SelectField label={label} {...rest} {...(p.value === undefined ? { defaultValue: defaultValue ?? "" } : {})} onChange={onChange ? (e) => onChange(e.target.value) : undefined}>
      <option value="">Choose a state</option>
      {STATES.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
    </SelectField>
  );
}

export const carName = (l: { year?: number | null; make?: string | null; model?: string | null; trim?: string | null }) => [l.year, l.make, l.model, l.trim].filter(Boolean).join(" ") || "Vehicle";

export function CarLink({ listing }: { listing: Listing }) {
  return <span className="inline-flex flex-wrap items-center gap-2"><Link className="link font-medium" href={`/vehicles/${listing.id}`}>{carName(listing)}</Link>{listing.is_demo && <DemoTag />}</span>;
}
