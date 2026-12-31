"use client";
import { Alert, Button, Checkbox, CostBars, DataTable, date, EmptyState, LineChart, money, MoneyField, PageHeader, Panel, SelectField, sentence, TextField } from "@dealerdefense/shared-ui";
import type { FinanceComparison, FinanceResult, Scenario } from "@dealerdefense/shared-types";
import { useRef, useState } from "react";
import { ErrorNote, Load } from "@/components/common";
import { api, post, useApi } from "@/lib/api";
import { amount, compact, formValues, fraction, int, useAction, type FormValues } from "@/lib/hooks";

type Kind = "loan" | "lease" | "refinance" | "cash";
type Row = { id: number; kind: Kind };
const NAMES: Record<Kind, string> = { loan: "Loan", lease: "Lease", refinance: "Refinance", cash: "Cash" };
const pct = (v: string | undefined) => (v ? `${Number(v).toFixed(2)}%` : "");

function Fields({ kind, n }: { kind: Kind; n: number }) {
  const percent = { inputMode: "decimal" as const, autoComplete: "off" };
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <TextField label="Name" name="label" required maxLength={80} defaultValue={kind === "loan" ? (n === 0 ? "Dealer loan" : "Credit union loan") : `${NAMES[kind]} option`} />
      {kind === "loan" && <>
        <SelectField label="Lender" name="lender_type" defaultValue={n === 0 ? "dealer" : "credit_union"}><option value="dealer">Dealership</option><option value="credit_union">Credit union</option><option value="bank">Bank</option><option value="other">Other</option></SelectField>
        <MoneyField label="Out-the-door price" name="purchase_total" required /><MoneyField label="Down payment" name="down_payment" />
        <TextField label="APR (%)" name="apr" required {...percent} /><TextField label="Months" name="term_months" type="number" min={1} max={120} defaultValue={60} required />
        <MoneyField label="Trade-in equity" name="trade_equity" hint="Minus if you owe more than it is worth" /><MoneyField label="Lender fees" name="lender_fees" />
        <MoneyField label="Payment you were quoted" name="quoted_payment" hint="Optional. Checked against the terms." />
      </>}
      {kind === "lease" && <>
        <MoneyField label="MSRP" name="msrp" required /><MoneyField label="Negotiated price" name="negotiated_price" required /><TextField label="Residual (%)" name="residual_percent" required {...percent} />
        <TextField label="Money factor" name="money_factor" {...percent} hint="Such as 0.00210, or enter an APR" /><TextField label="Or APR (%)" name="apr_equivalent" {...percent} /><TextField label="Months" name="term_months" type="number" min={6} max={72} defaultValue={36} required />
        <MoneyField label="Money down on the lease" name="cap_cost_reduction" /><MoneyField label="Acquisition fee" name="acquisition_fee" /><MoneyField label="Disposition fee" name="disposition_fee" /><MoneyField label="Other fees at signing" name="due_at_signing_fees" />
        <TextField label="Tax on payments (%)" name="payment_tax_rate" {...percent} /><TextField label="Miles allowed a year" name="allowed_miles_per_year" type="number" min={1000} max={50000} defaultValue={10000} /><TextField label="Miles you drive a year" name="expected_miles_per_year" type="number" min={0} max={100000} defaultValue={10000} /><MoneyField label="Charge per extra mile" name="excess_mile_charge" defaultValue="0.25" />
        <Checkbox className="self-center" name="acquisition_fee_capitalized" defaultChecked label="Acquisition fee is rolled into the lease" />
      </>}
      {kind === "refinance" && <>
        <MoneyField label="Loan balance" name="balance" required /><TextField label="Current APR (%)" name="current_apr" required {...percent} /><TextField label="Months left" name="remaining_months" type="number" min={1} max={120} required />
        <TextField label="New APR (%)" name="new_apr" required {...percent} /><TextField label="New term in months" name="new_term_months" type="number" min={1} max={120} required /><MoneyField label="Fees" name="fees" />
      </>}
      {kind === "cash" && <><MoneyField label="Out-the-door price" name="purchase_total" required /><MoneyField label="Trade-in equity" name="trade_equity" /></>}
    </div>
  );
}

function toInput(kind: Kind, v: FormValues): Record<string, unknown> {
  const m = (...keys: string[]) => Object.fromEntries(keys.map((k) => [k, amount(v[k])]));
  const base = { kind, label: v.label };
  if (kind === "cash") return compact({ ...base, ...m("purchase_total", "trade_equity") });
  if (kind === "loan") return compact({ ...base, lender_type: v.lender_type, ...m("purchase_total", "down_payment", "trade_equity", "lender_fees", "quoted_payment"), apr: amount(v.apr), term_months: int(v.term_months) });
  if (kind === "refinance") return compact({ ...base, ...m("balance", "fees"), current_apr: amount(v.current_apr), new_apr: amount(v.new_apr), remaining_months: int(v.remaining_months), new_term_months: int(v.new_term_months) });
  return compact({
    ...base, ...m("msrp", "negotiated_price", "money_factor", "cap_cost_reduction", "acquisition_fee", "disposition_fee", "due_at_signing_fees", "excess_mile_charge"), residual_percent: amount(v.residual_percent), apr_equivalent: amount(v.apr_equivalent),
    payment_tax_rate: fraction(v.payment_tax_rate), term_months: int(v.term_months), allowed_miles_per_year: int(v.allowed_miles_per_year), expected_miles_per_year: int(v.expected_miles_per_year), acquisition_fee_capitalized: v.acquisition_fee_capitalized === "on",
  });
}

const DETAIL: [string, (r: FinanceResult) => string | undefined][] = [
  ["Monthly payment", (r) => (r.kind === "cash" ? undefined : money(r.monthly_payment, { cents: true }))], ["Total cost", (r) => money(r.total_cost)], ["Amount financed", (r) => r.amount_financed && money(r.amount_financed)], ["Total interest", (r) => r.total_interest && money(r.total_interest)],
  ["Rent charge", (r) => r.total_rent_charge && money(r.total_rent_charge)], ["Residual value", (r) => r.residual_value && money(r.residual_value)], ["Money factor as APR", (r) => r.apr_equivalent && pct(r.apr_equivalent)], ["Due at signing", (r) => r.due_at_signing && money(r.due_at_signing)],
  ["Extra mileage", (r) => r.mileage_penalty && Number(r.mileage_penalty) > 0 ? money(r.mileage_penalty) : undefined], ["Cost per month, all in", (r) => r.effective_monthly_cost && money(r.effective_monthly_cost)], ["Payment now", (r) => r.current_payment && money(r.current_payment, { cents: true })], ["Saved over the loan", (r) => r.lifetime_saving && money(r.lifetime_saving)],
];

function Result({ c, onSave, saving, saved }: { c: FinanceComparison; onSave: (i: number) => void; saving: string | null; saved: Set<number> }) {
  const rows = DETAIL.filter(([, f]) => c.scenarios.some((s) => f(s.result)));
  const balance = c.scenarios.filter((s) => (s.result.schedule?.length ?? 0) > 1).slice(0, 3).map((s) => ({ name: s.label, points: s.result.schedule!.map((p) => ({ x: p.month, y: Number(p.balance) })) }));
  const bars = c.scenarios.map((s) => {
    const cost = Number(s.result.total_interest ?? s.result.total_rent_charge ?? 0);
    return { name: s.label, parts: [{ label: "Vehicle and fees", value: Math.max(Number(s.result.total_cost) - cost, 0) }, { label: "Cost of borrowing", value: Math.max(cost, 0) }] };
  });
  return (
    <div className="space-y-6">
      <Panel title="Comparison">
        <div className="space-y-6">
          {c.notes.length > 0 && <Alert tone="neutral"><ul className="space-y-1">{c.notes.map((n) => <li key={n}>{n}</li>)}</ul></Alert>}
          <CostBars caption="Total cost of each option" rows={bars} />
          {c.scenarios.flatMap((s, i) => [...(s.result.payment_check ? [<Alert key={`p${i}`} tone="warn" title={s.label}>{s.result.payment_check.text}</Alert>] : []), ...s.result.warnings.map((w) => <Alert key={w + i} tone="warn" title={s.label}>{w}</Alert>)])}
        </div>
      </Panel>
      <Panel title="Side by side" flush>
        <DataTable caption="Options side by side" rows={rows} rowKey={([l]) => l} columns={[{ key: "l", header: "", rowHeader: true, cell: ([l]) => l }, ...c.scenarios.map((s, i) => ({ key: String(i), header: s.label, align: "right" as const, cell: ([l, f]: (typeof rows)[number]) => <span className={l === "Total cost" ? "font-semibold" : ""}>{f(s.result) ?? "Not applicable"}</span> }))]} />
        <div className="flex flex-wrap gap-2 border-t border-line p-4">{c.scenarios.map((s, i) => <Button key={i} variant="secondary" disabled={saved.has(i)} busy={saving === `save${i}`} onClick={() => onSave(i)}>{saved.has(i) ? `Saved ${s.label}` : `Save ${s.label}`}</Button>)}</div>
      </Panel>
      {balance.length > 0 && <Panel title="What you still owe"><LineChart zero caption="Loan balance by month" xLabel="Month" series={balance} /></Panel>}
      <Panel title="Assumptions"><ul className="list-disc space-y-1 pl-5 text-muted">{[...new Set(c.scenarios.flatMap((s) => s.result.assumptions))].map((x) => <li key={x}>{x}</li>)}</ul></Panel>
    </div>
  );
}

export default function Page() {
  const a = useAction();
  const next = useRef(2);
  const forms = useRef(new Map<number, HTMLFormElement>());
  const [rows, setRows] = useState<Row[]>([{ id: 0, kind: "loan" }, { id: 1, kind: "loan" }]);
  const [result, setResult] = useState<FinanceComparison | null>(null);
  const [savedNow, setSavedNow] = useState<Set<number>>(new Set());
  const saved = useApi<Scenario[]>("/finance/scenarios");
  const out = useRef<HTMLDivElement>(null);
  const compare = () => {
    const list = rows.map((r) => forms.current.get(r.id)!);
    if (list.some((f) => !f.reportValidity())) return;
    void a.run("compare", async () => {
      setResult(await post<FinanceComparison>("/finance/compare", { scenarios: rows.map((r, i) => toInput(r.kind, formValues(list[i]!))) }));
      setSavedNow(new Set());
      requestAnimationFrame(() => { out.current?.scrollIntoView({ block: "start" }); out.current?.focus({ preventScroll: true }); });
    });
  };
  const save = (i: number) => a.run(`save${i}`, async () => { const s = result!.scenarios[i]!; await post("/finance/scenarios", { name: s.label, scenario: s.inputs }); setSavedNow((x) => new Set(x).add(i)); await saved.mutate(); });
  return (
    <>
      <PageHeader title="Financing" intro="Compare loans, leases, refinancing and cash by what each one costs in full. No credit check and no personal financial details are needed." />
      <div className="space-y-6">
        {rows.map((r, i) => (
          <Panel key={r.id} title={`Option ${i + 1}`} actions={<><SelectField label={`Type of option ${i + 1}`} hideLabel value={r.kind} onChange={(e) => setRows(rows.map((x) => (x.id === r.id ? { ...x, kind: e.target.value as Kind } : x)))}>{Object.entries(NAMES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</SelectField>{rows.length > 1 && <Button variant="quiet" onClick={() => setRows(rows.filter((x) => x.id !== r.id))}>Remove<span className="sr-only"> option {i + 1}</span></Button>}</>}>
            <form key={r.kind} ref={(f) => { if (f) forms.current.set(r.id, f); else forms.current.delete(r.id); }} onSubmit={(e) => { e.preventDefault(); compare(); }}><Fields kind={r.kind} n={i} /><button type="submit" className="sr-only" tabIndex={-1}>Compare options</button></form>
          </Panel>
        ))}
        <ErrorNote error={a.error} />
        <div className="flex flex-wrap gap-2"><Button busy={a.busy === "compare"} onClick={compare}>Compare options</Button>{rows.length < 6 && <Button variant="secondary" onClick={() => setRows([...rows, { id: next.current++, kind: "loan" }])}>Add an option</Button>}</div>
        <div ref={out} tabIndex={-1} className="scroll-mt-20 outline-none">{result && <Result c={result} onSave={save} saving={a.busy} saved={savedNow} />}</div>
        <Panel title="Saved options" flush>
          <Load state={saved}>{(list) => list.length ? <DataTable caption="Saved financing options" rows={list} rowKey={(s) => s.id} columns={[{ key: "n", header: "Name", rowHeader: true, cell: (s) => s.name }, { key: "k", header: "Type", cell: (s) => sentence(s.kind) }, { key: "m", header: "Monthly", align: "right", cell: (s) => (s.kind === "cash" ? "None" : money((s.result as unknown as FinanceResult).monthly_payment, { cents: true })) }, { key: "t", header: "Total cost", align: "right", cell: (s) => money((s.result as unknown as FinanceResult).total_cost) }, { key: "d", header: "Saved", cell: (s) => date(s.created_at) }, { key: "x", header: "", cell: (s) => <Button variant="quiet" onClick={() => a.run("delete", async () => { await api(`/finance/scenarios/${s.id}`, { method: "DELETE" }); await saved.mutate(); })}>Delete<span className="sr-only"> {s.name}</span></Button> }]} /> : <EmptyState title="Nothing saved yet">Save an option after comparing to keep its figures.</EmptyState>}</Load>
        </Panel>
      </div>
    </>
  );
}
