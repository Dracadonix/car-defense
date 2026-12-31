"use client";
import { buttonClass, EmptyState, PageHeader, Panel } from "@dealerdefense/shared-ui";
import type { NegotiationSummary } from "@dealerdefense/shared-types";
import Link from "next/link";
import { Load } from "@/components/common";
import { NegotiationTable } from "@/components/negotiation-table";
import { useApi } from "@/lib/api";

const LIVE = ["draft", "active", "paused", "expired"];

export default function Page() {
  const state = useApi<NegotiationSummary[]>("/negotiations", { refreshInterval: 20_000 });
  return (
    <>
      <PageHeader title="Negotiations" intro="Ask several dealerships for a written total, then bring the price down inside limits you set." actions={<Link className={buttonClass()} href="/negotiations/new">New negotiation</Link>} />
      <Load state={state}>{(rows) => {
        const live = rows.filter((r) => LIVE.includes(r.status));
        const done = rows.filter((r) => !LIVE.includes(r.status));
        if (!rows.length) return <Panel><EmptyState title="No negotiations yet" action={<Link className={buttonClass("secondary")} href="/discover">Find a vehicle</Link>}>Choose a car, set your target and maximum, and pick the dealerships to contact.</EmptyState></Panel>;
        return <div className="space-y-6">{live.length > 0 && <Panel title="Open" flush><NegotiationTable rows={live} /></Panel>}{done.length > 0 && <Panel title="Finished" flush><NegotiationTable rows={done} /></Panel>}</div>;
      }}</Load>
    </>
  );
}
