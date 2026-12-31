"use client";
import { Alert, Badge, Button, DataTable, date, EmptyState, PageHeader, Panel, SelectField } from "@dealerdefense/shared-ui";
import type { DocumentSummary, Negotiation, NegotiationSummary } from "@dealerdefense/shared-types";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { ErrorNote, Load } from "@/components/common";
import { api, useApi } from "@/lib/api";
import { DOC_TYPES, docType } from "@/lib/documents";
import { useAction, useConfig } from "@/lib/hooks";

const ACCEPT = ".pdf,.docx,.txt,.png,.jpg,.jpeg,.webp,.tif,.tiff,.gif";

function Upload() {
  const router = useRouter();
  const config = useConfig();
  const a = useAction();
  const [neg, setNeg] = useState("");
  const list = useApi<NegotiationSummary[]>("/negotiations");
  const detail = useApi<Negotiation>(neg ? `/negotiations/${neg}` : null);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- the address bar is only readable after mounting
  useEffect(() => setNeg(new URLSearchParams(window.location.search).get("negotiation") ?? ""), []);
  const max = config?.max_upload_mb ?? 20;
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const file = form.get("file");
    if (!(file instanceof File) || !file.size) { a.setError("Choose a file first."); return; }
    if (file.size > max * 1024 * 1024) { a.setError(`This file is larger than ${max} MB.`); return; }
    for (const k of ["negotiation_id", "thread_id"]) if (!form.get(k)) form.delete(k);
    void a.run("upload", async () => router.push(`/documents/${(await api<DocumentSummary>("/documents", { form })).id}`));
  };
  return (
    <Panel title="Check a document">
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label htmlFor="file" className="mb-1 block text-sm font-medium">File</label>
          <input id="file" name="file" type="file" required accept={ACCEPT} className="w-full rounded-md border border-dashed border-line-strong bg-raised p-4 file:mr-4 file:min-h-10 file:rounded-md file:border-0 file:bg-accent-fill file:px-4 file:font-medium file:text-white" />
          <p className="mt-1 text-sm text-muted">PDF, Word, text or a photo, up to {max} MB. Stored encrypted and visible only to you.</p>
        </div>
        <SelectField label="What is it?" name="doc_type" defaultValue="purchase_agreement">{DOC_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</SelectField>
        <SelectField label="Compare with a negotiation" name="negotiation_id" value={neg} onChange={(e) => setNeg(e.target.value)} hint="Differences from the written quote are listed.">
          <option value="">Do not compare</option>
          {list.data?.map((n) => <option key={n.id} value={n.id}>{n.title}</option>)}
        </SelectField>
        {neg && <SelectField label="Which dealership wrote it?" name="thread_id"><option value="">Choose for me</option>{detail.data?.threads.map((t) => <option key={t.id} value={t.id}>{t.dealership.name}</option>)}</SelectField>}
        <div className="space-y-3 sm:col-span-2"><ErrorNote error={a.error} /><Button type="submit" busy={a.busy === "upload"}>Upload and check</Button></div>
      </form>
    </Panel>
  );
}

export default function Page() {
  const state = useApi<DocumentSummary[]>("/documents", { refreshInterval: (d) => (d?.some((x) => x.status === "processing") ? 3000 : 0) });
  return (
    <>
      <PageHeader title="Document auditor" intro="Upload a quote, contract or financing form. Every charge is listed, questionable ones are explained, and the numbers are compared with what you negotiated." />
      <div className="space-y-6">
        <Upload />
        <Alert tone="neutral">This is not legal advice. For a question about whether a contract is valid, ask an attorney or your state consumer protection office.</Alert>
        <Panel title="Your documents" flush>
          <Load state={state}>{(rows) => rows.length ? (
            <DataTable caption="Your documents" rows={rows} rowKey={(d) => d.id} columns={[
              { key: "f", header: "File", rowHeader: true, cell: (d) => <Link className="link break-all" href={`/documents/${d.id}`}>{d.filename}</Link> },
              { key: "t", header: "Type", cell: (d) => docType(d.doc_type) },
              { key: "s", header: "Result", cell: (d) => d.status === "processing" ? <Badge tone="accent">Checking</Badge> : d.status === "failed" ? <Badge tone="bad">Could not be read</Badge> : <span>{d.finding_count} {d.finding_count === 1 ? "point" : "points"} to check{d.discrepancy_count > 0 && <>, <strong className="text-warn">{d.discrepancy_count} {d.discrepancy_count === 1 ? "difference" : "differences"}</strong></>}</span> },
              { key: "d", header: "Uploaded", cell: (d) => date(d.created_at) },
            ]} />
          ) : <EmptyState title="No documents yet">Nothing you upload is shared with a dealership.</EmptyState>}</Load>
        </Panel>
      </div>
    </>
  );
}
