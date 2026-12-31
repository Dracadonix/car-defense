"use client";
import { Alert, Button, buttonClass, DemoTag, EmptyState, integer, LineChart, Loading, money, PageHeader, Panel, sentence, shortDate, SourceTag } from "@dealerdefense/shared-ui";
import type { DealerRow, Market, Recall, VehicleDetail } from "@dealerdefense/shared-types";
import Link from "next/link";
import { useParams } from "next/navigation";
import { carName, ErrorNote, Load } from "@/components/common";
import { MarketView } from "@/components/market";
import { api, post, useApi } from "@/lib/api";
import { useAction } from "@/lib/hooks";

const FACTS: [string, string][] = [["vin", "VIN"], ["condition", "Condition"], ["mileage", "Mileage"], ["transmission", "Transmission"], ["drivetrain", "Drivetrain"], ["engine", "Engine"], ["fuel_type", "Fuel"], ["body_style", "Body style"], ["exterior_color", "Color"], ["clean_title", "Clean title"], ["one_owner", "One owner"], ["days_on_market", "Days listed"]];

function Others({ make, model, dealerId }: { make: string; model: string; dealerId?: string }) {
  const { data } = useApi<DealerRow[]>(`/dealerships?make=${encodeURIComponent(make)}&model=${encodeURIComponent(model)}`);
  const rows = data?.filter((d) => d.dealership.id !== dealerId).slice(0, 5);
  return (
    <Panel title={`Who else sells the ${model}`} flush>
      {!data ? <Loading /> : rows?.length ? <ul className="divide-y divide-line">{rows.map((r) => <li key={r.dealership.id} className="flex items-baseline justify-between gap-3 px-4 py-3"><span><span className="font-medium">{r.dealership.name}</span><span className="block text-sm text-muted">{r.inventory_count} in stock{r.dealership.distance != null ? `, ${r.dealership.distance} mi` : ""}</span></span><span className="num whitespace-nowrap">from {money(r.lowest_price)}</span></li>)}</ul> : <EmptyState title="No other dealerships known">Search for this model nearby to find more.</EmptyState>}
      <p className="border-t border-line px-4 py-3"><Link className="link" href={`/dealerships?make=${encodeURIComponent(make)}&model=${encodeURIComponent(model)}`}>Compare dealerships</Link></p>
    </Panel>
  );
}

function Detail({ d, reload }: { d: VehicleDetail; reload: () => unknown }) {
  const l = d.listing;
  const market = useApi<Market>(`/vehicles/${l.id}/market`, { revalidateOnFocus: false });
  const recalls = useApi<Recall[]>(l.make && l.model && l.year && !l.is_demo ? `/vehicles/${l.id}/recalls` : null, { revalidateOnFocus: false });
  const a = useAction();
  const show = (k: string): string => {
    const v = (l as unknown as Record<string, unknown>)[k];
    if (v === null || v === undefined) return "Unknown";
    if (typeof v === "boolean") return v ? "Yes" : "No";
    if (k === "mileage") return `${integer(v as number)} mi`;
    return k === "condition" ? sentence(String(v)) : String(v);
  };
  const history = d.price_history.map((h) => ({ x: new Date(h.at).getTime(), y: Number(h.price) }));
  return (
    <>
      <PageHeader
        title={carName(l)}
        intro={<span className="flex flex-wrap items-center gap-2">{l.is_demo && <DemoTag>Demo vehicle</DemoTag>}{l.dealership ? `${l.dealership.name}, ${[l.dealership.city, l.dealership.state].filter(Boolean).join(", ")}` : "Added by you"}{l.distance != null && ` (${l.distance} mi)`}</span>}
        actions={<><Button variant="secondary" busy={a.busy === "save"} aria-pressed={l.saved} onClick={() => a.run("save", async () => { if (l.saved) await api(`/saved-vehicles/${l.id}`, { method: "DELETE" }); else await post("/saved-vehicles", { listing_id: l.id }); await reload(); })}>{l.saved ? "Saved" : "Save"}</Button><Link className={buttonClass("secondary")} href={`/pricing?listing=${l.id}`}>Work out the full price</Link><Link className={buttonClass()} href={`/negotiations/new?listing=${l.id}`}>Negotiate</Link></>}
      />
      <ErrorNote error={a.error} />
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-6">
          <Panel title="Is the price fair?">
            <dl className="mb-5 flex flex-wrap items-end gap-x-8 gap-y-3 border-b border-line pb-4"><div><dt className="text-sm text-muted">Asking price <SourceTag level={(l.provenance.price as { level?: string } | undefined)?.level} /></dt><dd className="num font-head text-4xl font-semibold">{money(l.price, { empty: "Not given" })}</dd></div>{l.msrp && <div><dt className="text-sm text-muted">MSRP</dt><dd className="num text-xl">{money(l.msrp)}</dd></div>}</dl>
            <Load state={market} label="Comparing with similar cars">{(m) => <MarketView market={m} price={l.price} />}</Load>
          </Panel>
          <Panel title="Price history">
            {history.length > 1 ? <LineChart step caption="Advertised price over time" xLabel="On" formatX={shortDate} series={[{ name: "Advertised price", points: history }]} /> : <p className="text-muted">Only one price has been seen so far. Changes are recorded each time this car shows up in a search.</p>}
          </Panel>
        </div>
        <div className="min-w-0 space-y-6">
          <Panel title="Vehicle facts">
            <dl className="divide-y divide-line">{FACTS.map(([k, label]) => <div key={k} className="flex items-baseline justify-between gap-4 py-2 first:pt-0"><dt className="text-muted">{label}</dt><dd className="flex items-center gap-2 text-right break-all">{show(k)} <SourceTag level={(l.provenance[k] as { level?: string } | undefined)?.level} /></dd></div>)}</dl>
            {l.listing_url && <p className="mt-3"><a className="link" href={l.listing_url} target="_blank" rel="noopener noreferrer nofollow">Open the dealer&apos;s listing</a></p>}
          </Panel>
          <Panel title="Recalls and history">
            <div className="space-y-4">
              {l.is_demo ? <p className="text-muted">Recall lookups are skipped for invented cars.</p> : recalls.error ? <Alert tone="warn">Recalls could not be checked: {recalls.error.message}</Alert> : recalls.isLoading ? <Loading label="Checking recalls" /> : recalls.data?.length ? <ul className="space-y-3">{recalls.data.map((r) => <li key={r.campaign}><p className="font-medium">{r.component}</p><p className="text-sm text-muted">{r.summary}</p><p className="text-sm text-muted">Campaign {r.campaign}</p></li>)}</ul> : <p>No recall campaigns are listed for this model and year.</p>}
              {!l.is_demo && <p className="text-sm text-muted">Recalls cover the model, not this exact car. Check the VIN at <a className="link" href="https://www.nhtsa.gov/recalls" target="_blank" rel="noopener noreferrer">nhtsa.gov/recalls</a>.</p>}
              <Alert tone="neutral" title="Accident history">{d.accident_history.text}</Alert>
            </div>
          </Panel>
          {l.make && l.model && <Others make={l.make} model={l.model} dealerId={l.dealership?.id} />}
        </div>
      </div>
    </>
  );
}

export default function Page() {
  const { id } = useParams<{ id: string }>();
  const state = useApi<VehicleDetail>(`/vehicles/${id}`);
  return <Load state={state}>{(d) => <Detail d={d} reload={state.mutate} />}</Load>;
}
