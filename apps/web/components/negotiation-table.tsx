"use client";
import { Badge, DataTable, date, DemoTag, money, sentence, type Tone } from "@dealerdefense/shared-ui";
import type { NegotiationSummary } from "@dealerdefense/shared-types";
import Link from "next/link";

const tone: Record<string, Tone> = { active: "accent", paused: "warn", expired: "warn", completed: "good" };
export const StatusBadge = ({ status }: { status: string }) => <Badge tone={tone[status] ?? "neutral"}>{sentence(status)}</Badge>;

export function NegotiationTable({ rows }: { rows: NegotiationSummary[] }) {
  return (
    <DataTable
      caption="Negotiations" rows={rows} rowKey={(r) => r.id}
      columns={[
        { key: "car", header: "Vehicle", rowHeader: true, cell: (r) => <span className="inline-flex flex-wrap items-center gap-2"><Link className="link" href={`/negotiations/${r.id}`}>{r.title}</Link>{r.is_simulated && <DemoTag>Simulated</DemoTag>}</span> },
        { key: "status", header: "Status", cell: (r) => <span className="flex flex-wrap gap-1"><StatusBadge status={r.status} />{r.pending_approvals ? <Badge tone="warn">{r.pending_approvals} to approve</Badge> : null}</span> },
        { key: "best", header: "Best offer", align: "right", cell: (r) => money(r.best_otd, { empty: "None yet" }) },
        { key: "target", header: "Target", align: "right", cell: (r) => money(r.target_otd) },
        { key: "max", header: "Maximum", align: "right", cell: (r) => money(r.max_otd) },
        { key: "dealers", header: "Dealers", align: "right", cell: (r) => r.dealer_count },
        { key: "end", header: "Ends", cell: (r) => <span className="whitespace-nowrap">{date(r.expires_at)}</span> },
      ]}
    />
  );
}
