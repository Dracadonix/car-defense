"use client";
import { Alert, Badge, Button, Checkbox, date, DemoTag, Dialog, EmptyState, FindingList, MoneyField, money, PageHeader, Panel, SelectField, TextArea, TextField } from "@dealerdefense/shared-ui";
import type { DealerRow, FindingData, Quote } from "@dealerdefense/shared-types";
import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { carName, ErrorNote, Load, StateSelect } from "@/components/common";
import { api, post, useApi } from "@/lib/api";
import { amount, compact, formValues, useAction, useMe } from "@/lib/hooks";

function DealerForm({ row, onDone }: { row: DealerRow | null; onDone: () => void }) {
  const a = useAction();
  const d = row?.dealership;
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const body = compact(formValues(e.currentTarget));
    void a.run("save", async () => { await api(d ? `/dealerships/${d.id}` : "/dealerships", { method: d ? "PUT" : "POST", body }); onDone(); });
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid grid-cols-2 gap-3">
        <TextField label="Name" name="name" required maxLength={200} defaultValue={d?.name} className="col-span-2" />
        <TextField label="Street" name="street" defaultValue={d?.street ?? ""} className="col-span-2" />
        <TextField label="City" name="city" defaultValue={d?.city ?? ""} />
        <StateSelect name="state" defaultValue={d?.state} />
        <TextField label="ZIP code" name="zip_code" pattern="\d{5}" inputMode="numeric" defaultValue={d?.zip_code ?? ""} hint="Used for distance" />
        <TextField label="Phone" name="phone" type="tel" defaultValue={d?.phone ?? ""} />
        <TextField label="Sales email" name="email" type="email" defaultValue={d?.email ?? ""} hint="Needed to email quote requests" />
        <TextField label="Website" name="website" type="url" pattern="https?://.+" defaultValue={d?.website ?? ""} />
      </div>
      <ErrorNote error={a.error} />
      <div className="flex justify-end"><Button type="submit" busy={a.busy === "save"}>Save dealership</Button></div>
    </form>
  );
}

function QuoteForm({ row, onDone }: { row: DealerRow; onDone: () => void }) {
  const a = useAction();
  const id = useRef(1);
  const [lines, setLines] = useState<{ id: number; label: string; amount: string }[]>([]);
  const [findings, setFindings] = useState<FindingData[] | null>(null);
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void a.run("save", async () => {
      const r = await post<{ findings: FindingData[] }>("/quotes", compact({
        dealership_id: row.dealership.id, listing_id: v.listing_id, vehicle_price: amount(v.vehicle_price), otd_price: amount(v.otd_price), is_written: v.is_written === "on", notes: v.notes,
        line_items: lines.filter((l) => l.label.trim() && amount(l.amount)).map((l) => ({ label: l.label.trim(), amount: amount(l.amount) })),
      }));
      setFindings(r.findings);
      onDone();
    });
  };
  if (findings) return findings.length ? <><p className="mb-4">Saved. These lines are worth a question:</p><FindingList findings={findings} /></> : <p>Saved. Nothing in this quote stood out.</p>;
  return (
    <form onSubmit={submit} className="space-y-4">
      <SelectField label="Vehicle" name="listing_id"><option value="">Not linked to a listing</option>{row.inventory.map((l) => <option key={l.id} value={l.id}>{carName(l)}, {money(l.price)}</option>)}</SelectField>
      <div className="grid grid-cols-2 gap-3"><MoneyField label="Vehicle price" name="vehicle_price" /><MoneyField label="Out-the-door price" name="otd_price" hint="The total with tax and fees" /></div>
      {lines.map((l, i) => <div key={l.id} className="grid grid-cols-[minmax(0,1fr)_9rem] gap-2"><TextField label={`Line ${i + 1}`} value={l.label} placeholder="Doc fee" onChange={(e) => setLines((x) => x.map((y) => (y.id === l.id ? { ...y, label: e.target.value } : y)))} /><MoneyField label="Amount" value={l.amount} onChange={(e) => setLines((x) => x.map((y) => (y.id === l.id ? { ...y, amount: e.target.value } : y)))} /></div>)}
      <Button variant="secondary" onClick={() => setLines((x) => [...x, { id: id.current++, label: "", amount: "" }])}>Add a line</Button>
      <Checkbox label="I have this in writing" name="is_written" hint="Only written quotes are used as competing offers." />
      <TextArea label="Notes" name="notes" maxLength={2000} rows={2} />
      <ErrorNote error={a.error} />
      <div className="flex justify-end"><Button type="submit" busy={a.busy === "save"}>Save quote</Button></div>
    </form>
  );
}

export default function Page() {
  const me = useMe().data!;
  const [query, setQuery] = useState<string | null>(null);
  const [initial, setInitial] = useState({ make: "", model: "" });
  const [edit, setEdit] = useState<DealerRow | "new" | null>(null);
  const [quote, setQuote] = useState<DealerRow | null>(null);
  useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the address bar is only readable after mounting
    setInitial({ make: p.get("make") ?? "", model: p.get("model") ?? "" });
    setQuery(p.toString() ? `?${p}` : "");
  }, []);
  const state = useApi<DealerRow[]>(query === null ? null : `/dealerships${query}`);
  const quotes = useApi<Quote[]>("/quotes");
  const submit = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); setQuery(`?${new URLSearchParams(compact(formValues(e.currentTarget)) as Record<string, string>)}`); };
  const reload = () => { void state.mutate(); void quotes.mutate(); };
  return (
    <>
      <PageHeader title="Dealerships" intro="Compare stores that carry a car, by price, stock, distance and the quotes you have collected." actions={<Button variant="secondary" onClick={() => setEdit("new")}>Add a dealership</Button>} />
      <form key={initial.make + initial.model} onSubmit={submit} className="mb-6 grid grid-cols-2 items-end gap-3 rounded-lg border border-line bg-surface p-4 md:grid-cols-[1fr_1fr_8rem_9rem_auto]">
        <TextField label="Make" name="make" defaultValue={initial.make} /><TextField label="Model" name="model" defaultValue={initial.model} />
        <TextField label="ZIP code" name="zip_code" pattern="\d{5}" inputMode="numeric" defaultValue={me.user.zip_code ?? ""} />
        <SelectField label="Within" name="radius" defaultValue="100">{[25, 50, 100, 200, 500].map((r) => <option key={r} value={r}>{r} miles</option>)}</SelectField>
        <Button type="submit" className="max-md:col-span-2">Show dealerships</Button>
      </form>
      <Load state={state} label="Finding dealerships">{(rows) => rows.length === 0 ? <Panel><EmptyState title="No dealerships found" action={<Link className="link" href="/discover">Search for vehicles</Link>}>Dealerships appear here once a vehicle search finds them, or when you add one.</EmptyState></Panel> : (
        <ul className="grid gap-4 lg:grid-cols-2 3xl:grid-cols-3">
          {rows.map((r) => {
            const d = r.dealership;
            return (
              <li key={d.id} className="flex flex-col rounded-lg border border-line bg-surface p-4">
                <div className="flex items-start justify-between gap-3"><div className="min-w-0"><h2 className="text-xl">{d.name}</h2><p className="text-[0.95rem] text-muted">{[d.street, d.city, d.state].filter(Boolean).join(", ") || "Address unknown"}</p></div><div className="flex flex-wrap justify-end gap-1">{d.is_demo && <DemoTag />}{r.editable && <Badge>Added by you</Badge>}{d.distance != null && <Badge>{d.distance} mi</Badge>}</div></div>
                <dl className="mt-3 grid grid-cols-3 gap-3 border-y border-line py-3">
                  <div><dt className="text-sm text-muted">In stock</dt><dd className="num font-head text-xl font-semibold">{r.inventory_count}</dd></div>
                  <div><dt className="text-sm text-muted">Advertised from</dt><dd className="num font-head text-xl font-semibold">{money(r.lowest_price, { empty: "None" })}</dd></div>
                  <div><dt className="text-sm text-muted">Best total quote</dt><dd className="num font-head text-xl font-semibold">{money(r.best_quote_otd, { empty: "None yet" })}</dd></div>
                </dl>
                <div className="mt-3 flex-1 space-y-1 text-[0.95rem]">
                  <p>{[d.phone, d.email].filter(Boolean).join(", ") || <span className="text-muted">No contact details on file</span>}{d.website && <> <a className="link" href={d.website} target="_blank" rel="noopener noreferrer nofollow">Website</a></>}</p>
                  {r.configurations.length > 0 && <p className="text-muted">{r.configurations.slice(0, 4).join(", ")}{r.configurations.length > 4 ? ` and ${r.configurations.length - 4} more` : ""}</p>}
                  <p className="text-sm text-muted">{r.quote_count ? `${r.quote_count} quotes, latest ${date(r.last_quote_at)}. ` : ""}{r.reviews.text}</p>
                </div>
                <div className="mt-3 -ml-3 flex flex-wrap">
                  {r.inventory[0] && <Link className="inline-flex min-h-10 items-center rounded-md px-3 font-medium text-accent hover:bg-accent-soft" href={`/negotiations/new?listing=${r.inventory[0].id}`}>Request a quote</Link>}
                  {!d.is_demo && <Button variant="quiet" onClick={() => setQuote(r)}>Enter a quote</Button>}
                  {r.editable && <Button variant="quiet" onClick={() => setEdit(r)}>Edit</Button>}
                </div>
              </li>
            );
          })}
        </ul>
      )}</Load>
      {!!quotes.data?.length && (
        <Panel title="Quote history" flush className="mt-6"><ul className="divide-y divide-line">{quotes.data.slice(0, 20).map((q) => <li key={q.id} className="flex items-baseline justify-between gap-4 px-4 py-3"><span>{q.dealership.name} {q.is_simulated && <DemoTag>Simulated</DemoTag>}<span className="block text-sm text-muted">{date(q.created_at)}, {q.is_written ? "written" : "verbal"}{q.vehicle_price ? `, vehicle price ${money(q.vehicle_price)}` : ""}</span></span><span className="num font-medium">{money(q.otd_price, { empty: "No total" })}</span></li>)}</ul></Panel>
      )}
      <Dialog open={edit !== null} onClose={() => setEdit(null)} title={edit === "new" ? "Add a dealership" : "Edit dealership"}><DealerForm row={edit === "new" ? null : edit} onDone={() => { setEdit(null); reload(); }} /></Dialog>
      <Dialog open={quote !== null} onClose={() => setQuote(null)} title={`Quote from ${quote?.dealership.name ?? ""}`}>{quote && <QuoteForm row={quote} onDone={reload} />}</Dialog>
      <div className="mt-6"><Alert tone="neutral">DealerDefense does not collect reviews from sites that forbid it. Look up reviews yourself before you visit.</Alert></div>
    </>
  );
}
