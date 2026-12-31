"use client";
import { Alert, Button, Checkbox, date, EmptyState, FindingList, MoneyField, money, PageHeader, Panel, PriceSheet, sentence, Stat, TextField, SelectField } from "@dealerdefense/shared-ui";
import type { PriceAnalysis, VehicleDetail } from "@dealerdefense/shared-types";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { carName, ErrorNote, StateSelect } from "@/components/common";
import { MarketView } from "@/components/market";
import { get, post, useApi } from "@/lib/api";
import { amount, compact, formValues, fraction, useAction, useMe } from "@/lib/hooks";

type ChargeRow = { id: number; label: string; amount: string; kind: string };

function Form({ car, onDone }: { car: VehicleDetail | null; onDone: (a: PriceAnalysis) => void }) {
  const me = useMe().data!;
  const a = useAction();
  const next = useRef(1);
  const [rows, setRows] = useState<ChargeRow[]>([]);
  const add = () => setRows((r) => [...r, { id: next.current++, label: "", amount: "", kind: "fee" }]);
  const set = (id: number, patch: Partial<ChargeRow>) => setRows((r) => r.map((x) => (x.id === id ? { ...x, ...patch } : x)));
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    const m = (k: string) => amount(v[k]);
    void a.run("go", async () => onDone(await post<PriceAnalysis>("/pricing/analyses", {
      listing_id: car?.listing.id ?? null,
      otd: compact({
        vehicle_price: m("vehicle_price"), msrp: m("msrp"), dealer_discount: m("dealer_discount"), manufacturer_incentives: m("manufacturer_incentives"), regional_incentives: m("regional_incentives"), incentives_reduce_tax: v.incentives_reduce_tax === "on",
        doc_fee: m("doc_fee"), registration: m("registration"), delivery: m("delivery"), state: v.state, tax_rate_override: fraction(v.tax_rate_override), local_tax_rate: fraction(v.local_tax_rate), trade_in_allowance: m("trade_in_allowance"), trade_in_payoff: m("trade_in_payoff"), down_payment: m("down_payment"),
        charges: rows.filter((r) => r.label.trim() && amount(r.amount)).map((r) => ({ label: r.label.trim(), amount: amount(r.amount), kind: r.kind })),
      }),
    })));
  };
  return (
    <form onSubmit={submit} className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-2">
        <MoneyField label="Vehicle price" name="vehicle_price" required defaultValue={car?.listing.price ?? ""} />
        <MoneyField label="MSRP" name="msrp" defaultValue={car?.listing.msrp ?? ""} hint="New cars only" />
        <MoneyField label="Dealer discount" name="dealer_discount" />
        <MoneyField label="Manufacturer incentives" name="manufacturer_incentives" />
        <MoneyField label="Regional incentives" name="regional_incentives" />
        <StateSelect name="state" defaultValue={me.user.state} hint="Where you will register the car" />
      </div>
      <fieldset>
        <legend className="mb-2 font-medium">Fees and extras in the quote</legend>
        <div className="grid gap-3 sm:grid-cols-3"><MoneyField label="Documentation fee" name="doc_fee" /><MoneyField label="Title and registration" name="registration" /><MoneyField label="Delivery" name="delivery" /></div>
        <div className="mt-3 space-y-3">
          {rows.map((r, i) => (
            <div key={r.id} className="grid grid-cols-[minmax(0,1fr)_7.5rem] items-end gap-2 sm:grid-cols-[minmax(0,1fr)_8rem_9rem_auto]">
              <TextField label={`Charge ${i + 1}`} value={r.label} onChange={(e) => set(r.id, { label: e.target.value })} placeholder="Paint protection" maxLength={160} />
              <MoneyField label="Amount" value={r.amount} onChange={(e) => set(r.id, { amount: e.target.value })} />
              <SelectField label="Type" value={r.kind} onChange={(e) => set(r.id, { kind: e.target.value })}><option value="fee">Fee</option><option value="accessory">Accessory</option><option value="product">Product</option><option value="government">Government</option></SelectField>
              <Button variant="quiet" aria-label={`Remove charge ${i + 1}`} onClick={() => setRows((x) => x.filter((y) => y.id !== r.id))}>Remove</Button>
            </div>
          ))}
          <Button variant="secondary" onClick={add}>Add a charge</Button>
        </div>
      </fieldset>
      <details>
        <summary className="link w-fit">Tax, trade-in and down payment</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <TextField label="Local tax rate (%)" name="local_tax_rate" inputMode="decimal" hint="City and county, added to the state rate" />
          <TextField label="Total tax rate (%)" name="tax_rate_override" inputMode="decimal" hint="Replaces the state rate if you know it" />
          <MoneyField label="Trade-in allowance" name="trade_in_allowance" />
          <MoneyField label="Owed on the trade-in" name="trade_in_payoff" />
          <MoneyField label="Down payment" name="down_payment" />
          <Checkbox label="Incentives lower the taxable price" name="incentives_reduce_tax" hint="Uncommon. Ask your state." className="self-end" />
        </div>
      </details>
      <ErrorNote error={a.error} />
      <Button type="submit" busy={a.busy === "go"}>Calculate and check</Button>
    </form>
  );
}

function Result({ a, price }: { a: PriceAnalysis; price: string | null }) {
  const c = a.result.calculation;
  return (
    <div className="space-y-6">
      <Panel title="Itemized price">
        <PriceSheet caption="Estimated out-the-door price" lines={c.lines} total={c.otd_price} totalLabel={c.tax_included ? "Estimated out-the-door price" : "Estimated price before tax"} />
        <dl className="mt-2 grid grid-cols-2 gap-4 sm:grid-cols-3">
          {Number(c.optional_or_negotiable_total) > 0 && <Stat label="Optional or negotiable" value={money(c.optional_or_negotiable_total)} tone="warn" />}
          {Number(c.balance_due) !== Number(c.otd_price) && <Stat label="Left to pay or finance" value={money(c.balance_due)} />}
          {c.msrp_difference !== null && <Stat label="Compared with MSRP" value={money(c.msrp_difference)} note="MSRP alone does not make a price fair or unfair" />}
        </dl>
        <details className="mt-4"><summary className="link w-fit">Assumptions and formula</summary><ul className="mt-2 list-disc space-y-1 pl-5 text-[0.95rem]">{c.assumptions.map((x) => <li key={x}>{x}</li>)}<li>{c.formula}</li><li>State rules dated {c.rules_version}</li></ul></details>
      </Panel>
      {a.result.findings.length > 0 && <Panel title="Worth questioning"><FindingList findings={a.result.findings} /></Panel>}
      {a.result.market && <Panel title="Compared with the market"><MarketView market={a.result.market} price={price} /></Panel>}
    </div>
  );
}

export default function Page() {
  const [car, setCar] = useState<VehicleDetail | null | undefined>(undefined);
  const [result, setResult] = useState<PriceAnalysis | null>(null);
  const history = useApi<{ id: string; created_at: string; otd_price: string; verdict: string | null }[]>("/pricing/analyses");
  const a = useAction();
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("listing");
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the address bar is only readable after mounting
    if (id) get<VehicleDetail>(`/vehicles/${encodeURIComponent(id)}`).then(setCar, () => setCar(null)); else setCar(null);
  }, []);
  return (
    <>
      <PageHeader title="Price check" intro={car ? <>For the {carName(car.listing)}, listed at {money(car.listing.price)}</> : "Turn an advertised price into the total you would really pay, and see which charges you can question."} />
      <div className="grid items-start gap-6 xl:grid-cols-2">
        <div className="min-w-0 space-y-6">
          <Panel title="The quote">{car !== undefined && <Form key={car?.listing.id ?? "none"} car={car} onDone={(r) => { setResult(r); void history.mutate(); }} />}</Panel>
          {!!history.data?.length && (
            <Panel title="Earlier checks" flush>
              <ul className="divide-y divide-line">{history.data.slice(0, 8).map((h) => <li key={h.id} className="flex items-center justify-between gap-3 px-4 py-2"><span>{date(h.created_at, true)}{h.verdict ? <span className="text-muted">, {sentence(h.verdict).toLowerCase()}</span> : null}</span><Button variant="quiet" onClick={() => a.run("open", async () => setResult(await get<PriceAnalysis>(`/pricing/analyses/${h.id}`)))}><span className="num">{money(h.otd_price)}</span></Button></li>)}</ul>
            </Panel>
          )}
        </div>
        <div className="min-w-0" aria-live="polite">
          <ErrorNote error={a.error} />
          {result ? <Result a={result} price={String(result.inputs.vehicle_price ?? "")} /> : <Panel title="Result"><EmptyState title="Enter the vehicle price to begin">Add any fees the dealer has mentioned. You will see the full total, line by line.</EmptyState></Panel>}
          {result && !result.result.market && <div className="mt-6"><Alert tone="neutral">Open this from a vehicle page to compare the price with similar cars too.</Alert></div>}
        </div>
      </div>
    </>
  );
}
