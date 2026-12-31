"use client";
import { Alert, Button, DataTable, date, FindingList, integer, money, MoneyField, PageHeader, Panel, SelectField, sentence, Stat, TextArea, TextField } from "@dealerdefense/shared-ui";
import type { TradeResult } from "@dealerdefense/shared-types";
import { useRef, useState, type FormEvent } from "react";
import { carName, ErrorNote } from "@/components/common";
import { api, post, useApi } from "@/lib/api";
import { amount, formValues, int, useAction } from "@/lib/hooks";

const KINDS: Record<string, string> = { dealer: "Dealer", instant_offer: "Instant offer", private_party: "Private buyer", guide: "Price guide" };

function Result({ t }: { t: TradeResult }) {
  const r = t.result;
  const owes = Number(r.negative_equity) > 0;
  return (
    <Panel title={`${carName(t.vehicle)}, checked ${date(t.created_at)}`} flush>
      <dl className="grid gap-4 p-4 sm:grid-cols-3">
        <Stat label="Best offer" value={money(r.best_offer?.effective_value, { empty: "None yet" })} note={r.best_offer?.source} />
        <Stat label="Loan balance" value={money(r.loan_balance)} />
        <Stat label={owes ? "You would still owe" : "Equity toward the next car"} value={money(owes ? r.negative_equity : r.equity, { empty: "Unknown" })} tone={owes ? "bad" : "neutral"} />
      </dl>
      {r.offers.length > 0 && <DataTable caption="Trade-in offers" rows={r.offers} rowKey={(o, i) => `${o.source}-${i}`} columns={[
        { key: "s", header: "From", rowHeader: true, cell: (o) => <>{o.source}<span className="block text-sm font-normal text-muted">{KINDS[o.kind] ?? sentence(o.kind)}</span></> }, { key: "a", header: "Offered", align: "right", cell: (o) => money(o.amount) },
        { key: "p", header: "Added to the car price", align: "right", cell: (o) => (o.price_shift === null ? "Not given" : money(o.price_shift)) }, { key: "e", header: "Real value", align: "right", cell: (o) => <strong>{money(o.effective_value)}</strong> }, { key: "q", header: "After the loan", align: "right", cell: (o) => money(o.equity) },
      ]} />}
      <div className="space-y-4 p-4">
        {r.alerts.length > 0 && <FindingList findings={r.alerts} />}
        {r.market?.estimate && <Alert tone="neutral" title={`Similar cars are advertised around ${money(r.market.estimate)}`}>Based on {r.market.sample_size} listings. A trade-in offer is normally lower than an asking price.</Alert>}
        {r.notes.length > 0 && <ul className="list-disc pl-5 text-muted">{r.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
      </div>
    </Panel>
  );
}

export default function Page() {
  const a = useAction();
  const next = useRef(1);
  const [offers, setOffers] = useState([0]);
  const list = useApi<TradeResult[]>("/trade-ins");
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void a.run("check", async () => {
      await post("/trade-ins", {
        vehicle: { vin: v.vin || null, year: int(v.year), make: v.make || null, model: v.model || null, trim: v.trim || null, mileage: int(v.mileage), condition: v.condition, accident_history: v.accident_history, service_history: v.service_history, modifications: v.modifications || null },
        loan_balance: amount(v.loan_balance) ?? "0",
        offers: offers.filter((i) => v[`amount${i}`]).map((i) => ({ source: v[`source${i}`] || KINDS[v[`kind${i}`]!], kind: v[`kind${i}`], amount: amount(v[`amount${i}`]), purchase_price_with_trade: amount(v[`with${i}`]), purchase_price_without_trade: amount(v[`without${i}`]) })),
      });
      await list.mutate();
      requestAnimationFrame(() => document.getElementById("results")?.scrollIntoView({ block: "start" }));
    });
  };
  return (
    <>
      <PageHeader title="Trade-in" intro="Compare offers for your current car, and see whether a generous trade-in is being paid for by a higher price on the new one." />
      <div className="space-y-6">
        <form onSubmit={submit} className="space-y-6">
          <Panel title="Your car">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <TextField label="Year" name="year" type="number" min={1950} max={new Date().getFullYear() + 2} required /><TextField label="Make" name="make" required maxLength={60} /><TextField label="Model" name="model" required maxLength={80} /><TextField label="Trim" name="trim" maxLength={80} />
              <TextField label="Mileage" name="mileage" inputMode="numeric" required /><SelectField label="Condition" name="condition" defaultValue="good">{["excellent", "good", "fair", "poor"].map((c) => <option key={c} value={c}>{sentence(c)}</option>)}</SelectField>
              <SelectField label="Accidents" name="accident_history" defaultValue="unknown">{["none", "minor", "major", "unknown"].map((c) => <option key={c} value={c}>{sentence(c)}</option>)}</SelectField><SelectField label="Service records" name="service_history" defaultValue="unknown">{["complete", "partial", "none", "unknown"].map((c) => <option key={c} value={c}>{sentence(c)}</option>)}</SelectField>
              <TextField label="VIN" name="vin" minLength={17} maxLength={17} hint="Optional" className="col-span-2" /><MoneyField label="Loan balance" name="loan_balance" hint="Leave empty if it is paid off" className="col-span-2" />
              <TextArea label="Modifications" name="modifications" rows={2} maxLength={1000} className="col-span-2 lg:col-span-4" />
            </div>
          </Panel>
          <Panel title="Offers" actions={offers.length < 10 && <Button variant="quiet" onClick={() => setOffers([...offers, next.current++])}>Add an offer</Button>}>
            <div className="divide-y divide-line">
              {offers.map((i, n) => (
                <fieldset key={i} className="grid grid-cols-2 gap-3 py-4 first:pt-0 last:pb-0 lg:grid-cols-5">
                  <legend className="sr-only">Offer {n + 1}</legend>
                  <TextField label="From" name={`source${i}`} maxLength={120} /><SelectField label="Type" name={`kind${i}`}>{Object.entries(KINDS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</SelectField><MoneyField label="Amount" name={`amount${i}`} required={n > 0} />
                  <MoneyField label="New car price with trade" name={`with${i}`} /><MoneyField label="New car price without trade" name={`without${i}`} />
                </fieldset>
              ))}
            </div>
            <p className="mt-3 text-sm text-muted">Ask each dealer for the new car&apos;s price with and without your trade. The difference shows what the offer is really worth.</p>
          </Panel>
          <ErrorNote error={a.error} />
          <Button type="submit" busy={a.busy === "check"}>Check the offers</Button>
        </form>
        <section id="results" aria-label="Results" className="scroll-mt-20 space-y-6">
          {list.data?.map((t) => <div key={t.id}><Result t={t} /><div className="mt-1 flex items-center justify-end gap-2 text-sm text-muted">{integer(t.vehicle.mileage)} mi, {t.vehicle.condition} condition<Button variant="quiet" onClick={() => a.run("delete", async () => { await api(`/trade-ins/${t.id}`, { method: "DELETE" }); await list.mutate(); })}>Delete</Button></div></div>)}
        </section>
      </div>
    </>
  );
}
