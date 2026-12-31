"use client";
import { DataTable, date, EmptyState, PageHeader, Panel } from "@dealerdefense/shared-ui";
import type { Report } from "@dealerdefense/shared-types";
import Link from "next/link";
import { Load } from "@/components/common";
import { useApi } from "@/lib/api";

export default function Page() {
  const state = useApi<Report[]>("/reports");
  return <><PageHeader title="Reports" intro="A dated record of a negotiation: offers, savings, documents and every action taken." /><Panel flush><Load state={state}>{(rows) => rows.length ? <DataTable caption="Your reports" rows={rows} rowKey={(r) => r.id} columns={[{ key: "t", header: "Report", rowHeader: true, cell: (r) => <Link className="link" href={`/reports/${r.id}`}>{r.title}</Link> }, { key: "d", header: "Created", cell: (r) => date(r.created_at, true) }]} /> : <EmptyState title="No reports yet">Open a negotiation, choose Results, and create one.</EmptyState>}</Load></Panel></>;
}
