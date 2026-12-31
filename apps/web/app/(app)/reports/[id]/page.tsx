"use client";
import { buttonClass, DataTable, date, DemoTag, FindingList, money, PageHeader, Panel, sentence, Stat } from "@dealerdefense/shared-ui";
import type { ReportDetail } from "@dealerdefense/shared-types";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Load } from "@/components/common";
import { Savings, ThreadMetricsTable } from "@/components/savings";
import { useApi } from "@/lib/api";
import { docType } from "@/lib/documents";
import { useMe } from "@/lib/hooks";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  const me = useMe().data;
  const state = useApi<ReportDetail>(`/reports/${id}`);
  return (
    <Load state={state}>{(r) => {
      const { metrics: m, negotiation: n } = r.data;
      return (
        <>
          <PageHeader title={r.title} intro={<span className="flex flex-wrap items-center gap-2">{m.is_simulated && <DemoTag>Simulated</DemoTag>}<span>{m.vehicle}. Created {date(r.created_at, true)}.</span></span>} actions={me?.features.advanced_reports ? <><a className={buttonClass()} href={`/api/reports/${id}/download.pdf`} download>Download PDF</a><a className={buttonClass("secondary")} href={`/api/reports/${id}/download.csv`} download>Download CSV</a></> : <Link className={buttonClass("secondary")} href="/account">Downloads need a paid plan</Link>} />
          <div className="space-y-6">
            <Panel title="Summary"><dl className="grid grid-cols-2 gap-4 lg:grid-cols-4"><Stat label="Best quote" value={money(m.best?.final_otd, { empty: "None" })} note={m.best?.dealer} /><Stat label="Target" value={money(n.target_otd)} /><Stat label="Maximum" value={money(n.max_otd)} /><Stat label="Messages sent" value={m.messages_sent} note={m.hours_elapsed !== null ? `Over ${Math.max(0.1, Number(m.hours_elapsed)).toFixed(1)} hours` : undefined} /></dl></Panel>
            <Panel title="By dealership" flush><ThreadMetricsTable m={m} /></Panel>
            <Panel title="Savings" flush><Savings m={m} /></Panel>
            {r.data.documents.map((d, i) => <Panel key={i} title={d.filename}><p className="mb-3 text-muted">{docType(d.type)}</p>{!!d.comparison.discrepancies?.length && <div className="-mx-4 mb-4"><DataTable caption="Differences" rows={d.comparison.discrepancies} rowKey={(x, j) => `${x.field}-${j}`} columns={[{ key: "f", header: "Difference", rowHeader: true, cell: (x) => x.field }, { key: "e", header: "Agreed", align: "right", cell: (x) => x.expected }, { key: "a", header: "Document", align: "right", cell: (x) => x.actual }]} /></div>}{d.findings.length ? <FindingList findings={d.findings} /> : <p>No points to check.</p>}</Panel>)}
            <Panel title="Timeline" flush><DataTable caption="Everything that happened" rows={r.data.timeline} rowKey={(_, i) => String(i)} columns={[{ key: "t", header: "Time", cell: (e) => <span className="whitespace-nowrap">{date(e.at, true)}</span> }, { key: "w", header: "Who", cell: (e) => sentence(e.actor.replace("agent:", "")) }, { key: "s", header: "What", rowHeader: true, cell: (e) => <span className="font-normal">{e.summary}</span> }]} /></Panel>
          </div>
        </>
      );
    }}</Load>
  );
}
