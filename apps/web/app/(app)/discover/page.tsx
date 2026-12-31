"use client";
import { Badge, Button, Checkbox, cx, Dialog, EmptyState, integer, MoneyField, money, PageHeader, Panel, SelectField, TextField, date } from "@dealerdefense/shared-ui";
import type { Listing, SavedSearch, SavedVehicle, SearchCriteria, S, VinDecode } from "@dealerdefense/shared-types";
import { Bookmark, BookmarkCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { AddVehicle } from "@/components/add-vehicle";
import { CompareDialog } from "@/components/compare";
import { CarLink, ErrorNote, Load } from "@/components/common";
import { api, post, refresh, useApi } from "@/lib/api";
import { compact, formValues, int, useAction, useMe } from "@/lib/hooks";

const YEAR = new Date().getFullYear();

function toCriteria(v: Record<string, string>): SearchCriteria {
  return compact({
    make: v.make, model: v.model, trim: v.trim, year_min: int(v.year_min), year_max: int(v.year_max), mileage_max: int(v.mileage_max), price_min: int(v.price_min), price_max: int(v.price_max),
    transmission: v.transmission, drivetrain: v.drivetrain, body_style: v.body_style, condition: v.condition, zip_code: v.zip_code, radius: int(v.radius), sort: v.sort,
    clean_title: v.clean_title ? true : null, one_owner: v.one_owner ? true : null, vin: v.vin?.toUpperCase(),
  }) as SearchCriteria;
}
const describe = (c: Record<string, unknown>) => [c.condition, c.year_min || c.year_max ? `${c.year_min ?? ""}-${c.year_max ?? ""}` : null, c.make, c.model, c.trim, c.price_max ? `under ${money(c.price_max as number)}` : null, c.transmission].filter(Boolean).join(" ") || "Any vehicle";

function Results({ data, selected, toggle, onSaved }: { data: S["SearchOut"]; selected: string[]; toggle: (id: string) => void; onSaved: (l: Listing) => void }) {
  return (
    <ul className="divide-y divide-line">
      {data.listings.map((l) => (
        <li key={l.id} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-x-3 gap-y-1 px-4 py-4">
          <input type="checkbox" aria-label={`Compare ${l.year} ${l.model} ${l.trim ?? ""} at ${money(l.price)}`} checked={selected.includes(l.id)} disabled={!selected.includes(l.id) && selected.length >= 5} onChange={() => toggle(l.id)} className="mt-1 size-5 accent-accent-fill" />
          <div className="min-w-0">
            <CarLink listing={l} />
            <p className="text-[0.95rem] text-muted">{[l.condition === "certified" ? "Certified" : l.condition === "new" ? "New" : l.condition === "used" ? "Used" : null, l.mileage != null ? `${integer(l.mileage)} mi` : "Mileage unknown", l.transmission, l.drivetrain, l.exterior_color].filter(Boolean).join(", ")}</p>
            <p className="text-[0.95rem] text-muted">{l.dealership ? `${l.dealership.name}, ${l.dealership.city ?? ""}` : "Private or unknown seller"}{l.distance != null ? `, ${l.distance} mi away` : ""}{l.days_on_market != null ? `. Listed ${l.days_on_market} days` : ""}</p>
          </div>
          <div className="flex flex-col items-end gap-1">
            <span className="num font-head text-xl font-semibold">{money(l.price, { empty: "No price" })}</span>
            {l.msrp && <span className="num text-sm text-muted">MSRP {money(l.msrp)}</span>}
            <button type="button" aria-pressed={l.saved} onClick={() => onSaved(l)} className="inline-flex min-h-9 items-center gap-1.5 rounded-md px-2 text-sm text-accent hover:bg-accent-soft">{l.saved ? <BookmarkCheck aria-hidden className="size-4" /> : <Bookmark aria-hidden className="size-4" />}{l.saved ? "Saved" : "Save"}</button>
          </div>
        </li>
      ))}
    </ul>
  );
}

function VinLookup() {
  const [data, setData] = useState<VinDecode | null>(null);
  const a = useAction();
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const vin = formValues(e.currentTarget).vin?.toUpperCase();
    void a.run("vin", async () => { setData(null); setData(await api<VinDecode>(`/vehicles/decode/${encodeURIComponent(vin ?? "")}`)); });
  };
  return (
    <Panel title="Look up a VIN">
      <form onSubmit={submit} className="flex items-end gap-2">
        <TextField label="VIN" name="vin" required minLength={17} maxLength={17} pattern="[A-HJ-NPR-Za-hj-npr-z0-9]{17}" title="17 letters and digits, without I, O or Q" autoComplete="off" className="flex-1" />
        <Button type="submit" variant="secondary" busy={a.busy === "vin"}>Decode</Button>
      </form>
      <div className="mt-3 space-y-3">
        <ErrorNote error={a.error} />
        {data && (
          <>
            {data.messages.map((m) => <p key={m} className="text-warn">{m}</p>)}
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2">{Object.entries(data.fields).filter(([, f]) => f.value).map(([k, f]) => <div key={k}><dt className="text-sm text-muted">{k.replace(/_/g, " ")}</dt><dd>{f.value}</dd></div>)}</dl>
            <p className="text-sm text-muted">Source: NHTSA, {data.clean_decode && data.check_digit_ok ? "verified decode" : "reported with warnings"}.</p>
          </>
        )}
      </div>
    </Panel>
  );
}

export default function Page() {
  const me = useMe().data!;
  const saved = useApi<SavedVehicle[]>("/saved-vehicles");
  const searches = useApi<SavedSearch[]>("/saved-searches");
  const [criteria, setCriteria] = useState<SearchCriteria | null>(null);
  const [data, setData] = useState<S["SearchOut"] | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [comparing, setComparing] = useState(false);
  const [adding, setAdding] = useState(false);
  const [saving, setSaving] = useState(false);
  const [more, setMore] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const a = useAction();

  const run = (c: SearchCriteria, append = false) => a.run(append ? "more" : "search", async () => {
    const r = await post<S["SearchOut"]>("/vehicles/search", c);
    setCriteria(c);
    setData((old) => (append && old ? { ...r, listings: [...old.listings, ...r.listings] } : r));
    if (!append) setSelected([]);
  });
  const fill = (c: Record<string, unknown>) => {
    const f = form.current;
    if (!f) return;
    f.reset();
    for (const [k, v] of Object.entries(c)) {
      const el = f.elements.namedItem(k);
      if (el instanceof HTMLInputElement && el.type === "checkbox") el.checked = Boolean(v);
      else if (el instanceof HTMLInputElement || el instanceof HTMLSelectElement) el.value = String(v);
    }
  };
  // Links from notifications open a saved search, and buying profiles pass their criteria along.
  const opened = useRef(false);
  useEffect(() => {
    if (opened.current) return;
    const query = new URLSearchParams(window.location.search);
    const id = query.get("search");
    if (!id && query.size) {
      opened.current = true;
      fill({ zip_code: me.user.zip_code ?? "", ...Object.fromEntries(query) });
      form.current?.requestSubmit();
      return;
    }
    const s = searches.data?.find((x) => x.id === id);
    if (!s) return;
    opened.current = true;
    fill(s.criteria);
    void run(s.criteria as SearchCriteria);
  });
  const submit = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); void run(toCriteria(formValues(e.currentTarget))); };
  const toggleSaved = (l: Listing) => a.run("save", async () => {
    if (l.saved) await api(`/saved-vehicles/${l.id}`, { method: "DELETE" }); else await post("/saved-vehicles", { listing_id: l.id });
    setData((d) => d && { ...d, listings: d.listings.map((x) => (x.id === l.id ? { ...x, saved: !l.saved } : x)) });
    await saved.mutate();
  });
  const saveSearch = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void a.run("save-search", async () => { await post("/saved-searches", { name: v.name, criteria, monitor: v.monitor === "on" }); setSaving(false); await refresh("/saved-searches"); });
  };
  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  return (
    <>
      <PageHeader title="Find a vehicle" actions={<Button variant="secondary" onClick={() => setAdding(true)}>Add a vehicle by hand</Button>} />
      <div className="grid items-start gap-6 xl:grid-cols-[22rem_minmax(0,1fr)] xl:grid-rows-[auto_1fr] 3xl:grid-cols-[22rem_minmax(0,1fr)_24rem]">
        <Panel title="Search" className="xl:row-span-2">
          <form ref={form} onSubmit={submit} className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <TextField label="Make" name="make" placeholder="Honda" maxLength={60} />
              <TextField label="Model" name="model" placeholder="Civic" maxLength={80} />
              <SelectField label="Condition" name="condition"><option value="">Any</option><option value="new">New</option><option value="used">Used</option><option value="certified">Certified</option></SelectField>
              <MoneyField label="Highest price" name="price_max" />
              <TextField label="From year" name="year_min" inputMode="numeric" pattern="\d{4}" placeholder={String(YEAR - 5)} />
              <TextField label="To year" name="year_max" inputMode="numeric" pattern="\d{4}" />
              <TextField label="ZIP code" name="zip_code" inputMode="numeric" pattern="\d{5}" defaultValue={me.user.zip_code ?? ""} autoComplete="postal-code" />
              <SelectField label="Within" name="radius" defaultValue="50">{[10, 25, 50, 100, 200, 500].map((r) => <option key={r} value={r}>{r} miles</option>)}</SelectField>
            </div>
            <Button variant="quiet" aria-expanded={more} onClick={() => setMore(!more)}>{more ? "Fewer filters" : "More filters"}</Button>
            <div className={cx("grid grid-cols-2 gap-3", !more && "hidden")}>
              <TextField label="Trim" name="trim" maxLength={120} />
              <TextField label="Highest mileage" name="mileage_max" inputMode="numeric" />
              <SelectField label="Transmission" name="transmission"><option value="">Any</option><option>Automatic</option><option>Manual</option></SelectField>
              <SelectField label="Drivetrain" name="drivetrain"><option value="">Any</option><option>FWD</option><option>RWD</option><option>AWD</option><option>4WD</option></SelectField>
              <TextField label="Body style" name="body_style" placeholder="SUV" maxLength={40} />
              <MoneyField label="Lowest price" name="price_min" />
              <TextField label="VIN" name="vin" pattern="[A-HJ-NPR-Za-hj-npr-z0-9]{17}" title="17 letters and digits" className="col-span-2" />
              <Checkbox label="Clean title reported" name="clean_title" className="col-span-2" />
              <Checkbox label="One owner reported" name="one_owner" className="col-span-2" />
            </div>
            <SelectField label="Sort by" name="sort" defaultValue="price"><option value="price">Lowest price</option><option value="mileage">Lowest mileage</option><option value="distance">Nearest</option></SelectField>
            <Button type="submit" busy={a.busy === "search"} className="w-full">Search</Button>
          </form>
        </Panel>
        <div className="min-w-0 space-y-6">
          <ErrorNote error={a.error} />
          <Panel flush title={data ? `${data.total.toLocaleString("en-US")} ${data.total === 1 ? "vehicle" : "vehicles"}` : "Results"} actions={data && <>{selected.length > 0 && <Button variant="secondary" disabled={selected.length < 2} onClick={() => setComparing(true)}>{selected.length < 2 ? "Pick another to compare" : `Compare ${selected.length}`}</Button>}<Button variant="secondary" onClick={() => setSaving(true)}>Save this search</Button></>}>
            {!data && <EmptyState title="Search to see cars for sale">Fill in as much or as little as you like. Nothing here needs financial details.</EmptyState>}
            {data?.errors.map((e, i) => <div key={i} className="p-4"><ErrorNote error={`${String(e.source ?? "A source")}: ${String(e.message ?? e.error ?? "not available")}`} /></div>)}
            {data && data.listings.length === 0 && <EmptyState title="No matches">Try a wider radius, more years or a higher price.</EmptyState>}
            {data && data.listings.length > 0 && <Results data={data} selected={selected} toggle={toggle} onSaved={toggleSaved} />}
            {data && criteria && data.listings.length < data.total && <div className="border-t border-line p-4 text-center"><Button variant="secondary" busy={a.busy === "more"} onClick={() => run({ ...criteria, offset: data.listings.length } as SearchCriteria, true)}>Show more</Button></div>}
          </Panel>
        </div>
        <div className="min-w-0 space-y-6 xl:col-start-2 3xl:col-start-3 3xl:row-start-1">
          <Panel title="Saved vehicles" flush id="saved">
            <Load state={saved}>{(rows) => rows.length ? <ul className="divide-y divide-line">{rows.map((r) => <li key={r.id} className="flex items-start justify-between gap-3 px-4 py-3"><div className="min-w-0"><CarLink listing={r.listing} /><p className="text-sm text-muted">{r.listing.dealership?.name ?? "Added by you"}</p></div><span className="num font-medium">{money(r.listing.price, { empty: "No price" })}</span></li>)}</ul> : <EmptyState title="Nothing saved yet">Save a car to get price-drop alerts.</EmptyState>}</Load>
          </Panel>
          <Panel title="Saved searches" flush id="searches">
            <Load state={searches}>{(rows) => rows.length ? (
              <ul className="divide-y divide-line">
                {rows.map((s) => (
                  <li key={s.id} className="px-4 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-medium">{s.name}</span>{s.monitor && <Badge tone="accent">Monitoring</Badge>}</div>
                    <p className="text-sm text-muted">{describe(s.criteria)}{s.last_run_at ? `. Checked ${date(s.last_run_at, true)}, ${s.last_result_count} found` : ""}</p>
                    {s.last_error && <p className="text-sm text-bad">{s.last_error}</p>}
                    <div className="mt-1 -ml-3 flex flex-wrap">
                      <Button variant="quiet" onClick={() => { fill(s.criteria); void run(s.criteria as SearchCriteria); }}>Run</Button>
                      <Button variant="quiet" onClick={() => a.run("monitor", async () => { await api(`/saved-searches/${s.id}`, { method: "PUT", body: { name: s.name, criteria: s.criteria, monitor: !s.monitor } }); await searches.mutate(); })}>{s.monitor ? "Stop monitoring" : "Monitor"}</Button>
                      <Button variant="quiet" onClick={() => a.run("delete", async () => { await api(`/saved-searches/${s.id}`, { method: "DELETE" }); await searches.mutate(); })}>Delete</Button>
                    </div>
                  </li>
                ))}
              </ul>
            ) : <EmptyState title="No saved searches">Run a search, then save it to repeat or monitor it.</EmptyState>}</Load>
          </Panel>
          <VinLookup />
        </div>
      </div>
      <AddVehicle open={adding} onClose={() => setAdding(false)} />
      {comparing && <CompareDialog ids={selected} onClose={() => setComparing(false)} />}
      <Dialog open={saving} onClose={() => setSaving(false)} title="Save this search">
        <form onSubmit={saveSearch} className="space-y-4">
          <TextField label="Name" name="name" required maxLength={120} defaultValue={criteria ? describe(criteria as Record<string, unknown>).slice(0, 120) : ""} />
          <Checkbox label="Tell me about new matches" name="monitor" hint="Checked about every six hours. Part of paid plans." />
          <ErrorNote error={a.error} />
          <div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setSaving(false)}>Cancel</Button><Button type="submit" busy={a.busy === "save-search"}>Save search</Button></div>
        </form>
      </Dialog>
      <p className="mt-6 text-sm text-muted">Looking for a store instead? <Link className="link" href="/dealerships">Compare dealerships</Link></p>
    </>
  );
}
