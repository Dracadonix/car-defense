"use client";
import { Alert, Badge, Button, buttonClass, DemoTag, EmptyState, Loading, money, PageHeader, Panel, SelectField, TextField } from "@dealerdefense/shared-ui";
import type { DealerRow, Negotiation, SavedVehicle, Suggestion, VehicleDetail } from "@dealerdefense/shared-types";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { CarLink, carName, ErrorNote, Load } from "@/components/common";
import { AutonomyConsent, LimitFields, ModePicker, readLimits, type Mode } from "@/components/mandate";
import { errorText, post, useApi } from "@/lib/api";
import { formValues, useAction, useConfig, useMe } from "@/lib/hooks";

type Channel = "email" | "manual" | "simulated";
type Pick = { channel: Channel; email: string };

function Setup({ d }: { d: VehicleDetail }) {
  const l = d.listing;
  const me = useMe().data!;
  const config = useConfig();
  const router = useRouter();
  const a = useAction();
  const [mode, setMode] = useState<Mode>("approval_required");
  const [consent, setConsent] = useState(false);
  const [picked, setPicked] = useState<Record<string, Pick>>({});
  const [suggest, setSuggest] = useState<Suggestion | null>(null);
  const [suggestError, setSuggestError] = useState<string | null>(null);
  const dealers = useApi<DealerRow[]>(`/dealerships?make=${encodeURIComponent(l.make ?? "")}&model=${encodeURIComponent(l.model ?? "")}&radius=500`);
  const own = useApi<DealerRow[]>("/dealerships?radius=500");
  useEffect(() => { post<Suggestion>("/negotiations/suggest-limits", { listing_id: l.id }).then(setSuggest, (e: unknown) => setSuggestError(errorText(e))); }, [l.id]);

  const start = (r: DealerRow): Pick => ({ channel: r.dealership.is_demo ? "simulated" : config?.email && r.dealership.email ? "email" : "manual", email: r.dealership.email ?? "" });
  // Demo cars pair only with demo dealerships, so an invented listing is never used against a real store.
  const seen = new Set<string>();
  const rows = [...(dealers.data ?? []), ...(own.data ?? []).filter((r) => r.editable)].filter((r) => r.dealership.is_demo === l.is_demo && !seen.has(r.dealership.id) && seen.add(r.dealership.id))
    .sort((x, y) => Number(y.dealership.id === l.dealership?.id) - Number(x.dealership.id === l.dealership?.id));
  const toggle = (r: DealerRow) => setPicked((p) => { const n = { ...p }; if (n[r.dealership.id]) delete n[r.dealership.id]; else n[r.dealership.id] = start(r); return n; });
  const patch = (id: string, x: Partial<Pick>) => setPicked((p) => ({ ...p, [id]: { ...p[id]!, ...x } }));
  const count = Object.keys(picked).length;

  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    if (!count) { a.setError("Choose at least one dealership to contact."); return; }
    void a.run("create", async () => {
      const n = await post<Negotiation>("/negotiations", {
        listing_id: l.id, mode, confirm_autonomy: mode === "bounded_autonomy" && consent, buyer_name: v.buyer_name, ...readLimits(v),
        dealers: Object.entries(picked).map(([id, p]) => ({ dealership_id: id, channel: p.channel, contact_email: p.channel === "email" && p.email ? p.email : null })),
      });
      router.push(`/negotiations/${n.id}`);
    });
  };
  if (!dealers.data || !own.data || (!suggest && !suggestError)) return <Loading label="Preparing suggested limits" />;
  return (
    <form onSubmit={submit} className="grid items-start gap-6 xl:grid-cols-2">
      <div className="min-w-0 space-y-6">
        <Panel title="Vehicle"><div className="flex items-baseline justify-between gap-4"><CarLink listing={l} /><span className="num font-head text-xl font-semibold">{money(l.price, { empty: "No price" })}</span></div></Panel>
        <Panel title="Your limits">
          {suggest && <div className="mb-4"><Alert tone="neutral" title={suggest.target_otd ? `Suggested: aim for ${money(suggest.target_otd)}, stop at ${money(suggest.max_otd)}` : "No suggestion available"}><ul className="list-disc pl-5">{suggest.reasons.map((r) => <li key={r}>{r}</li>)}</ul></Alert></div>}
          {suggestError && <div className="mb-4"><ErrorNote error={suggestError} /></div>}
          <LimitFields d={{ target_otd: suggest?.target_otd, max_otd: suggest?.max_otd }} />
        </Panel>
      </div>
      <div className="min-w-0 space-y-6">
        <Panel title="Dealerships to contact" flush actions={<Link href="/dealerships" className="link">Add a dealership</Link>}>
          {rows.length === 0 ? <EmptyState title="No dealerships for this car yet">Add the dealership that sells it, then come back.</EmptyState> : (
            <ul className="max-h-[32rem] divide-y divide-line overflow-y-auto">
              {rows.map((r) => {
                const p = picked[r.dealership.id];
                const id = `dealer-${r.dealership.id}`;
                return (
                  <li key={id} className="px-4 py-3">
                    <div className="flex items-start gap-3">
                      <input id={id} type="checkbox" checked={Boolean(p)} onChange={() => toggle(r)} className="mt-0.5 size-5 shrink-0 accent-accent-fill" />
                      <label htmlFor={id} className="min-w-0 flex-1"><span className="flex flex-wrap items-center gap-2 font-medium">{r.dealership.name}{r.dealership.is_demo && <DemoTag />}{r.dealership.id === l.dealership?.id && <Badge tone="accent">Has this car</Badge>}</span><span className="block text-sm text-muted">{r.inventory_count ? `${r.inventory_count} in stock from ${money(r.lowest_price)}` : "Stock unknown"}{r.dealership.distance != null ? `, ${r.dealership.distance} mi` : ""}</span></label>
                    </div>
                    {p && !r.dealership.is_demo && (
                      <div className="mt-2 grid gap-3 pl-8 sm:grid-cols-2">
                        <SelectField label="Contact by" value={p.channel} onChange={(e) => patch(r.dealership.id, { channel: e.target.value as Channel })}><option value="manual">Message I send myself</option><option value="email" disabled={!config?.email}>Email{config?.email ? "" : " (not set up)"}</option></SelectField>
                        {p.channel === "email" && <TextField label="Sales email" type="email" required value={p.email} onChange={(e) => patch(r.dealership.id, { email: e.target.value })} />}
                      </div>
                    )}
                    {p && r.dealership.is_demo && <p className="mt-1 pl-8 text-sm text-muted">Replies come from a simulator. No one is contacted.</p>}
                  </li>
                );
              })}
            </ul>
          )}
        </Panel>
        <Panel title="Permission">
          <div className="space-y-4">
            <ModePicker mode={mode} setMode={setMode} canAuto={Boolean(me.features.bounded_autonomy)} />
            {mode === "bounded_autonomy" && <AutonomyConsent checked={consent} onChange={setConsent} />}
            <TextField label="Name on messages" name="buyer_name" required maxLength={120} defaultValue={me.user.full_name ?? ""} hint="Every message says that DealerDefense is an automated assistant working for you." />
          </div>
        </Panel>
        <ErrorNote error={a.error} />
        <div className="flex justify-end"><Button type="submit" busy={a.busy === "create"}>Create negotiation</Button></div>
      </div>
    </form>
  );
}

function PickCar() {
  const saved = useApi<SavedVehicle[]>("/saved-vehicles");
  return <Panel title="Choose a vehicle" flush><Load state={saved}>{(rows) => rows.length ? <ul className="divide-y divide-line">{rows.map((r) => <li key={r.id} className="flex items-center justify-between gap-4 px-4 py-3"><span>{carName(r.listing)} {r.listing.is_demo && <DemoTag />}<span className="block text-sm text-muted">{r.listing.dealership?.name ?? "Added by you"}, {money(r.listing.price, { empty: "no price" })}</span></span><a className={buttonClass("secondary")} href={`/negotiations/new?listing=${r.listing.id}`}>Choose</a></li>)}</ul> : <EmptyState title="Save a vehicle first" action={<Link className={buttonClass("secondary")} href="/discover">Find a vehicle</Link>}>A negotiation starts from one car.</EmptyState>}</Load></Panel>;
}

export default function Page() {
  const [id, setId] = useState<string | null | undefined>(undefined);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- the address bar is only readable after mounting
  useEffect(() => setId(new URLSearchParams(window.location.search).get("listing")), []);
  const car = useApi<VehicleDetail>(id ? `/vehicles/${encodeURIComponent(id)}` : null, { revalidateOnFocus: false });
  return <><PageHeader title="New negotiation" intro="Nothing is sent when you create it. You start it from the next page." />{id === undefined ? <Loading /> : id ? <Load state={car}>{(d) => <Setup d={d} />}</Load> : <PickCar />}</>;
}
