"use client";
import { Button, Checkbox, Dialog, money, MoneyField, Panel, SelectField, sentence, TextArea, TextField } from "@dealerdefense/shared-ui";
import type { PurchaseProfile, S } from "@dealerdefense/shared-types";
import { useState, type FormEvent } from "react";
import { api, useApi } from "@/lib/api";
import { amount, formValues, int, useAction } from "@/lib/hooks";
import { ErrorNote, Load } from "./common";

type Criteria = Partial<S["ProfileCriteria"]>;
const list = (v: string | undefined) => (v ?? "").split(",").map((x) => x.trim()).filter(Boolean);
const FINANCING = { undecided: "Not decided", cash: "Cash", own_lender: "My own bank or credit union", dealer: "Dealer financing", lease: "Lease" };
const TIMELINE = { now: "As soon as possible", this_month: "This month", three_months: "Within three months", researching: "Just researching" };

function Edit({ p, onClose, onSaved }: { p: PurchaseProfile | null; onClose: () => void; onSaved: () => Promise<unknown> }) {
  const a = useAction();
  const c = (p?.criteria ?? {}) as Criteria;
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void a.run("save", async () => {
      await api(p ? `/profiles/${p.id}` : "/profiles", { method: p ? "PUT" : "POST", body: { name: v.name, criteria: {
        makes: list(v.makes), models: list(v.models), trims: list(v.trims), preferred_dealerships: list(v.preferred_dealerships), year_min: int(v.year_min), year_max: int(v.year_max), transmission: v.transmission, mileage_max: int(v.mileage_max), budget_max: amount(v.budget_max),
        radius: int(v.radius) ?? 50, max_fees: amount(v.max_fees), has_trade_in: v.has_trade_in === "on", trade_in_notes: v.trade_in_notes || null, financing: v.financing, timeline: v.timeline,
      } } });
      await onSaved();
      onClose();
    });
  };
  return (
    <Dialog open wide onClose={onClose} title={p ? "Edit buying profile" : "New buying profile"}>
      <form onSubmit={submit} className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <TextField label="Profile name" name="name" required maxLength={120} defaultValue={p?.name} placeholder="Family SUV" className="col-span-2 sm:col-span-4" />
        <TextField label="Makes" name="makes" defaultValue={c.makes?.join(", ")} hint="Separate with commas" className="col-span-2" /><TextField label="Models" name="models" defaultValue={c.models?.join(", ")} className="col-span-2" />
        <TextField label="Trims" name="trims" defaultValue={c.trims?.join(", ")} className="col-span-2" /><TextField label="Year from" name="year_min" type="number" min={1950} max={2100} defaultValue={c.year_min ?? ""} /><TextField label="Year to" name="year_max" type="number" min={1950} max={2100} defaultValue={c.year_max ?? ""} />
        <MoneyField label="Budget" name="budget_max" defaultValue={c.budget_max ?? ""} /><MoneyField label="Most in fees" name="max_fees" defaultValue={c.max_fees ?? ""} /><TextField label="Most miles" name="mileage_max" inputMode="numeric" defaultValue={c.mileage_max ?? ""} /><TextField label="Distance (mi)" name="radius" type="number" min={1} max={500} defaultValue={c.radius ?? 50} />
        <SelectField label="Transmission" name="transmission" defaultValue={c.transmission ?? "any"}>{["any", "automatic", "manual"].map((x) => <option key={x} value={x}>{sentence(x)}</option>)}</SelectField>
        <SelectField label="Paying with" name="financing" defaultValue={c.financing ?? "undecided"}>{Object.entries(FINANCING).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</SelectField>
        <SelectField label="When" name="timeline" defaultValue={c.timeline ?? "researching"} className="col-span-2">{Object.entries(TIMELINE).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</SelectField>
        <TextField label="Dealerships you prefer" name="preferred_dealerships" defaultValue={c.preferred_dealerships?.join(", ")} className="col-span-2 sm:col-span-4" />
        <Checkbox label="I have a car to trade in" name="has_trade_in" defaultChecked={c.has_trade_in} className="col-span-2 sm:col-span-4" />
        <TextArea label="Notes on the trade-in" name="trade_in_notes" rows={2} maxLength={1000} defaultValue={c.trade_in_notes ?? ""} className="col-span-2 sm:col-span-4" />
        <div className="col-span-2 space-y-3 sm:col-span-4"><ErrorNote error={a.error} /><Button type="submit" busy={a.busy === "save"}>Save profile</Button></div>
      </form>
    </Dialog>
  );
}

const describe = (c: Criteria) => [[...(c.makes ?? []), ...(c.models ?? [])].join(", ") || "Any car", c.budget_max && `up to ${money(c.budget_max)}`, c.mileage_max && `under ${c.mileage_max.toLocaleString("en-US")} mi`, `within ${c.radius ?? 50} mi`].filter(Boolean).join(", ");
const query = (c: Criteria) => {
  const q = new URLSearchParams();
  const one = { make: c.makes?.[0], model: c.models?.[0], year_min: c.year_min, year_max: c.year_max, price_max: c.budget_max, mileage_max: c.mileage_max, radius: c.radius };
  for (const [k, v] of Object.entries(one)) if (v) q.set(k, String(v));
  return `/discover?${q}`;
};

export function Profiles() {
  const state = useApi<PurchaseProfile[]>("/profiles");
  const a = useAction();
  const [edit, setEdit] = useState<PurchaseProfile | "new" | null>(null);
  return (
    <Panel title="Buying profiles" flush actions={<Button variant="secondary" onClick={() => setEdit("new")}>Add a profile</Button>}>
      {a.error && <div className="p-4"><ErrorNote error={a.error} /></div>}
      <Load state={state}>{(rows) => rows.length ? <ul className="divide-y divide-line">{rows.map((p) => <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"><div><p className="font-medium">{p.name}</p><p className="text-muted">{describe(p.criteria as Criteria)}</p></div><div className="flex gap-1"><a className="link self-center px-3" href={query(p.criteria as Criteria)}>Search</a><Button variant="quiet" onClick={() => setEdit(p)}>Edit<span className="sr-only"> {p.name}</span></Button><Button variant="quiet" onClick={() => a.run("d", async () => { await api(`/profiles/${p.id}`, { method: "DELETE" }); await state.mutate(); })}>Delete<span className="sr-only"> {p.name}</span></Button></div></li>)}</ul> : <p className="p-4 text-muted">Save what you are looking for, then search with it in one step.</p>}</Load>
      {edit && <Edit p={edit === "new" ? null : edit} onClose={() => setEdit(null)} onSaved={() => state.mutate()} />}
    </Panel>
  );
}
