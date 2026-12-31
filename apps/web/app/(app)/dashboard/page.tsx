"use client";
import { Badge, buttonClass, DemoTag, EmptyState, money, PageHeader, Panel, Stat, date } from "@dealerdefense/shared-ui";
import type { Dashboard } from "@dealerdefense/shared-types";
import Link from "next/link";
import { Load } from "@/components/common";
import { NegotiationTable } from "@/components/negotiation-table";
import { useApi } from "@/lib/api";

function Content({ d }: { d: Dashboard }) {
  const live = d.negotiations;
  const best = d.best_offers[0];
  const newcomer = !live.length && !d.saved_vehicles && !d.saved_searches;
  return (
    <div className="space-y-6">
      {newcomer ? (
        <Panel title="Start here">
          <p className="max-w-[60ch] text-muted">Find a car first. From its page you can check the price, see who else sells one and open a negotiation.</p>
          <div className="mt-4 flex flex-wrap gap-2"><Link href="/discover" className={buttonClass()}>Find a vehicle</Link><Link href="/documents" className={buttonClass("secondary")}>Check a contract you already have</Link></div>
        </Panel>
      ) : (
        <dl className="grid grid-cols-2 gap-x-6 gap-y-5 rounded-lg border border-line bg-surface p-4 sm:p-5 lg:grid-cols-5">
          <Stat label="Best written offer" value={best ? money(best.otd_price) : "None yet"} note={best ? <>{best.dealership.name} {best.is_simulated && <DemoTag>Simulated</DemoTag>}</> : undefined} />
          <Stat label="Target price" value={live[0] ? money(live[0].target_otd) : "Not set"} note={live[0]?.title} />
          <Stat label="Authorized maximum" value={live[0] ? money(live[0].max_otd) : "Not set"} note={live[0] ? "Including tax and fees" : undefined} />
          <Stat label="Negotiated savings" value={d.savings.negotiated ? money(d.savings.negotiated) : "None yet"} note={d.savings.simulated_negotiated ? `${money(d.savings.simulated_negotiated)} in simulations, not counted` : "Written quotes only"} tone={d.savings.negotiated ? "good" : undefined} />
          <Stat label="Verified savings" value={d.savings.verified ? money(d.savings.verified) : "None yet"} note="From uploaded purchase documents" tone={d.savings.verified ? "good" : undefined} />
        </dl>
      )}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-6">
          {d.actions.length > 0 && (
            <Panel title="Waiting for you" flush>
              <ul className="divide-y divide-line">{d.actions.map((a) => <li key={a.id}><Link href={a.link ?? "/dashboard"} className="block px-4 py-3 hover:bg-raised"><span className="font-medium">{a.title}</span><span className="block text-[0.95rem] text-muted">{a.body}</span></Link></li>)}</ul>
            </Panel>
          )}
          <Panel title="Active negotiations" flush actions={live.length > 0 && <Link className="link" href="/negotiations">All negotiations</Link>}>
            {live.length ? <NegotiationTable rows={live} /> : <EmptyState title="No active negotiations">Open a car and choose Negotiate to ask dealerships for written prices.</EmptyState>}
          </Panel>
          <Panel title="Best offers" flush>
            {d.best_offers.length ? (
              <ul className="divide-y divide-line">
                {d.best_offers.map((q) => (
                  <li key={q.id} className="flex items-baseline justify-between gap-4 px-4 py-3">
                    <span className="min-w-0"><span className="font-medium">{q.dealership.name}</span> {q.is_simulated && <DemoTag>Simulated</DemoTag>}<span className="block text-sm text-muted">{q.is_written ? "Written" : "Verbal"}, {date(q.created_at)}</span></span>
                    <span className="num font-head text-lg font-semibold">{money(q.otd_price)}</span>
                  </li>
                ))}
              </ul>
            ) : <EmptyState title="No offers yet">Quotes from dealerships appear here, lowest out-the-door price first.</EmptyState>}
          </Panel>
        </div>
        <div className="min-w-0 space-y-6">
          <Panel title="Latest dealer replies" flush>
            {d.recent_replies.length ? <ul className="divide-y divide-line">{d.recent_replies.map((r) => <li key={r.id}><Link href={`/negotiations/${r.negotiation_id}`} className="block px-4 py-3 hover:bg-raised"><span className="flex flex-wrap items-center gap-2 font-medium">{r.dealer}{r.is_simulated && <DemoTag>Simulated</DemoTag>}</span><span className="block text-[0.95rem] text-muted">{r.summary}</span></Link></li>)}</ul> : <EmptyState title="No replies yet" />}
          </Panel>
          <Panel title="Document alerts" flush>
            {d.document_alerts.length ? <ul className="divide-y divide-line">{d.document_alerts.map((a) => <li key={a.id}><Link href={`/documents/${a.id}`} className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-raised"><span className="min-w-0 truncate">{a.filename}</span>{a.status === "failed" ? <Badge tone="bad">Could not be read</Badge> : a.discrepancies ? <Badge tone="bad">{a.discrepancies} differences</Badge> : a.high ? <Badge tone="warn">{a.high} important</Badge> : <Badge>Notes</Badge>}</Link></li>)}</ul> : <EmptyState title="Nothing to review" />}
          </Panel>
          <Panel title="Your research">
            <ul className="space-y-2"><li><Link className="link" href="/discover#saved">{d.saved_vehicles} saved {d.saved_vehicles === 1 ? "vehicle" : "vehicles"}</Link></li><li><Link className="link" href="/discover#searches">{d.saved_searches} saved {d.saved_searches === 1 ? "search" : "searches"}</Link></li></ul>
          </Panel>
        </div>
      </div>
    </div>
  );
}

export default function Page() {
  const state = useApi<Dashboard>("/dashboard", { refreshInterval: 20_000 });
  return <><PageHeader title="Dashboard" actions={<Link href="/discover" className={buttonClass("secondary")}>Find a vehicle</Link>} /><Load state={state}>{(d) => <Content d={d} />}</Load></>;
}
