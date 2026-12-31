"use client";
import { Alert, Button, buttonClass, chargeClass, DataTable, date, DemoTag, FindingList, Loading, money, PageHeader, Panel } from "@dealerdefense/shared-ui";
import type { DocumentDetail } from "@dealerdefense/shared-types";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorNote, Load } from "@/components/common";
import { api, post, useApi } from "@/lib/api";
import { docType, fieldName, fieldValue } from "@/lib/documents";
import { useAction } from "@/lib/hooks";

const place = (page: number | null | undefined, section?: string | null) => [page ? `Page ${page}` : null, section].filter(Boolean).join(", ");

function Text({ id }: { id: string }) {
  const state = useApi<string[]>(`/documents/${id}/text`);
  return <Load state={state}>{(pages) => pages.length ? <div className="space-y-4">{pages.map((p, i) => <section key={i} aria-label={`Page ${i + 1}`}><h3 className="text-sm text-muted">Page {i + 1}</h3><pre tabIndex={0} className="mt-1 max-h-96 overflow-auto rounded-md bg-raised p-3 font-body text-[0.95rem] whitespace-pre-wrap">{p}</pre></section>)}</div> : <p className="text-muted">No text was found.</p>}</Load>;
}

function Detail({ d, reload }: { d: DocumentDetail; reload: () => Promise<unknown> }) {
  const a = useAction();
  const router = useRouter();
  const [text, setText] = useState(false);
  const [sure, setSure] = useState(false);
  const c = d.comparison;
  const x = d.extracted;
  const fields = Object.entries(x.fields ?? {});
  const totals = ([["Total of payments", x.derived?.total_of_payments], ["Finance charge", x.derived?.finance_charge], ["Total cost of the contract", x.derived?.total_contract_cost]] as const).filter(([, v]) => v);
  return (
    <>
      <PageHeader title={d.filename} intro={`${docType(d.doc_type)}, uploaded ${date(d.created_at)}${d.page_count ? `, ${d.page_count} ${d.page_count === 1 ? "page" : "pages"}` : ""}${d.delete_after ? `. Deleted automatically on ${date(d.delete_after)}` : ""}`} actions={<>
        <a className={buttonClass("secondary")} href={`/api/documents/${d.id}/file`} download>Download original</a>
        <Button variant="secondary" disabled={d.status === "processing"} busy={a.busy === "again"} onClick={() => a.run("again", async () => { await post(`/documents/${d.id}/reanalyze`); await reload(); })}>Check again</Button>
        {sure ? <Button variant="danger" busy={a.busy === "delete"} onClick={() => a.run("delete", async () => { await api(`/documents/${d.id}`, { method: "DELETE" }); router.push("/documents"); })}>Delete for good</Button> : <Button variant="danger" onClick={() => setSure(true)}>Delete</Button>}
      </>} />
      <div className="space-y-6">
        <ErrorNote error={a.error} />
        {d.status === "processing" && <Panel><Loading label="Reading and checking the document" /></Panel>}
        {d.status === "failed" && <Alert tone="bad" live title="This document could not be checked">{d.error}</Alert>}
        {d.status === "ready" && (
          <>
            {x.note && <Alert tone="neutral">{x.note}</Alert>}
            {c.status && c.status !== "not_applicable" && (
              <Panel title="Compared with your negotiated offer" flush={Boolean(c.discrepancies?.length)}>
                {c.reference_is_simulated && <p className={c.discrepancies?.length ? "px-4 pt-4" : "mb-2"}><DemoTag>Simulated</DemoTag> <span className="text-muted">The offer came from a simulated dealer.</span></p>}
                {c.discrepancies?.length ? (
                  <>
                    <div className="p-4"><Alert tone={Number(c.total_impact) > 0 ? "bad" : "warn"} title={Number(c.total_impact) > 0 ? `The document costs you ${money(c.total_impact, { cents: true })} more than agreed` : `${c.discrepancies.length} ${c.discrepancies.length === 1 ? "difference" : "differences"} from what you agreed`}>Ask for a corrected document before you sign.</Alert></div>
                    <DataTable caption="Differences from your negotiated offer" rows={c.discrepancies} rowKey={(r, i) => `${r.field}-${i}`} columns={[
                      { key: "f", header: "Item", rowHeader: true, cell: (r) => <>{r.field}<span className="block max-w-[60ch] max-sm:min-w-64 text-[0.95rem] font-normal text-muted">{r.explanation}</span></> },
                      { key: "e", header: "Agreed", align: "right", cell: (r) => r.expected }, { key: "a", header: "Document", align: "right", cell: (r) => <strong>{r.actual}</strong> },
                      { key: "i", header: "Effect on you", align: "right", cell: (r) => <span className={r.worse_for_buyer ? "text-bad" : "text-good"}>{r.impact ? `${money(Math.abs(Number(r.impact)), { cents: true })} ${r.worse_for_buyer ? "more" : "less"}` : r.worse_for_buyer ? "Worse" : "Better"}</span> },
                      { key: "p", header: "Where", cell: (r) => place(r.page, r.section) || "Not located" },
                    ]} />
                  </>
                ) : <p>{c.text ?? "No differences were found."}</p>}
                {!!c.matched?.length && <p className={c.discrepancies?.length ? "px-4 pb-4 text-muted" : "mt-2 text-muted"}>Matches: {c.matched.map((m) => m).join(", ")}.</p>}
              </Panel>
            )}
            <Panel title="Points to check">{d.findings.length ? <FindingList findings={d.findings} /> : <p className="text-muted">Nothing stood out. That does not mean the document is right, so read it before you sign.</p>}</Panel>
            <div className="grid items-start gap-6 xl:grid-cols-2">
              <Panel title="Charges" flush={Boolean(x.charges?.length)}>
                {x.charges?.length ? <DataTable caption="Charges in the document" rows={x.charges} rowKey={(r, i) => `${r.label}-${i}`} columns={[{ key: "l", header: "Charge", rowHeader: true, cell: (r) => <>{r.label}<span className="block text-sm font-normal text-muted">{chargeClass(r.charge_class)}</span></> }, { key: "a", header: "Amount", align: "right", cell: (r) => money(r.amount, { cents: true }) }, { key: "p", header: "Where", cell: (r) => place(r.page, r.section) || "Not located" }]} /> : <p className="text-muted">No itemized charges were found.</p>}
              </Panel>
              <Panel title="Figures" flush={fields.length > 0}>
                {fields.length ? <DataTable caption="Figures read from the document" rows={fields} rowKey={([k]) => k} columns={[{ key: "k", header: "Figure", rowHeader: true, cell: ([k]) => fieldName(k) }, { key: "v", header: "Value", align: "right", cell: ([k, v]) => fieldValue(k, v.value) }, { key: "q", header: "Text in the document", cell: ([, v]) => <span className="text-muted">{v.quote}{v.page ? ` (page ${v.page})` : ""}</span> }]} /> : <p className="text-muted">No figures were found.</p>}
                {totals.length > 0 && <dl className="space-y-1 border-t border-line p-4">{totals.map(([l, v]) => <div key={l} className="flex justify-between gap-4"><dt className="text-muted">{l}, calculated</dt><dd className="num font-medium">{money(v, { cents: true })}</dd></div>)}</dl>}
              </Panel>
            </div>
            {!!x.notable_terms?.length && <Panel title="Terms worth reading"><ul className="space-y-4">{x.notable_terms.map((t, i) => <li key={i}><p className="font-medium">{t.topic}</p><p>{t.summary}</p><blockquote className="mt-1 border-l-2 border-line-strong pl-3 text-muted">{t.quote}{t.page ? ` (page ${t.page})` : ""}</blockquote></li>)}</ul></Panel>}
          </>
        )}
        {d.status !== "processing" && <Panel title="Text we read" actions={<Button variant="quiet" aria-expanded={text} onClick={() => setText(!text)}>{text ? "Hide" : "Show"}</Button>}>{text ? <Text id={d.id} /> : <p className="text-muted">Compare it with the original if a figure looks wrong. {x.method === "claude" ? "Claude read the terms, and every figure was matched back to this text." : "A rules engine read the terms."}</p>}</Panel>}
        {d.negotiation_id && <p><Link className="link" href={`/negotiations/${d.negotiation_id}`}>Back to the negotiation</Link></p>}
      </div>
    </>
  );
}

export default function Page() {
  const { id } = useParams<{ id: string }>();
  const state = useApi<DocumentDetail>(`/documents/${id}`, { refreshInterval: (d) => (d?.status === "processing" ? 1500 : 0) });
  return <Load state={state}>{(d) => <Detail d={d} reload={() => state.mutate()} />}</Load>;
}
