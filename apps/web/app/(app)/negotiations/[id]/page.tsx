"use client";
import { Alert, Badge, Button, cx, DataTable, date, DemoTag, Dialog, LineChart, MoneyField, money, PageHeader, Panel, SelectField, sentence, shortDate, TextField } from "@dealerdefense/shared-ui";
import type { AuditTrail, Metrics, Negotiation, Report, Thread } from "@dealerdefense/shared-types";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState, type FormEvent, type KeyboardEvent } from "react";
import { ErrorNote, Load } from "@/components/common";
import { AutonomyConsent, LimitFields, ModePicker, readLimits, type Mode } from "@/components/mandate";
import { StatusBadge } from "@/components/negotiation-table";
import { Savings, ThreadMetricsTable } from "@/components/savings";
import { ThreadView } from "@/components/thread";
import { api, post, useApi } from "@/lib/api";
import { amount, compact, formValues, int, useAction, useMe } from "@/lib/hooks";

const MODES: Record<string, string> = { observer: "Observer", approval_required: "Approval required", bounded_autonomy: "Bounded autonomy" };

function EditLimits({ n, onClose, onSaved }: { n: Negotiation; onClose: () => void; onSaved: (n: Negotiation) => void }) {
  const me = useMe().data!;
  const a = useAction();
  const [mode, setMode] = useState<Mode>(n.mode as Mode);
  const [consent, setConsent] = useState(false);
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const limits = readLimits(formValues(e.currentTarget));
    void a.run("save", async () => { onSaved(await api<Negotiation>(`/negotiations/${n.id}`, { method: "PATCH", body: { mode, limits, confirm_autonomy: consent } })); onClose(); });
  };
  return <Dialog open onClose={onClose} title="Change limits" wide><form onSubmit={submit} className="space-y-5"><LimitFields d={n} /><ModePicker mode={mode} setMode={setMode} canAuto={Boolean(me.features.bounded_autonomy)} />{mode === "bounded_autonomy" && <AutonomyConsent checked={consent} onChange={setConsent} />}<ErrorNote error={a.error} /><div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={a.busy === "save"}>Save limits</Button></div></form></Dialog>;
}

function Finish({ n, onClose, onSaved }: { n: Negotiation; onClose: () => void; onSaved: (n: Negotiation) => void }) {
  const a = useAction();
  const [bought, setBought] = useState("");
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void a.run("save", async () => {
      const terms = compact({ apr: amount(v.apr), term_months: int(v.term_months), monthly_payment: amount(v.monthly_payment), down_payment: amount(v.down_payment), trade_in_value: amount(v.trade_in_value) });
      onSaved(await post<Negotiation>(`/negotiations/${n.id}/complete`, { purchased_thread_id: bought || null, agreed_terms: bought ? terms : {} }));
      onClose();
    });
  };
  return (
    <Dialog open onClose={onClose} title="Finish this negotiation">
      <form onSubmit={submit} className="space-y-4">
        <p>This records your decision here. It does not tell or accept anything from a dealership.</p>
        <SelectField label="Which dealership did you choose?" value={bought} onChange={(e) => setBought(e.target.value)}><option value="">None of them</option>{n.threads.map((t) => <option key={t.id} value={t.id}>{t.dealership.name}, {money(t.current_otd, { empty: "no quote" })}</option>)}</SelectField>
        {bought && <fieldset><legend className="mb-2">Terms you agreed, if any. Your contract is checked against them.</legend><div className="grid grid-cols-2 gap-3"><TextField label="APR (%)" name="apr" inputMode="decimal" /><TextField label="Months" name="term_months" inputMode="numeric" /><MoneyField label="Monthly payment" name="monthly_payment" /><MoneyField label="Down payment" name="down_payment" /><MoneyField label="Trade-in value" name="trade_in_value" /></div></fieldset>}
        <ErrorNote error={a.error} />
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={a.busy === "save"}>Finish</Button></div>
      </form>
    </Dialog>
  );
}

function Audit({ id }: { id: string }) {
  const state = useApi<AuditTrail>(`/negotiations/${id}/audit`);
  return <Load state={state}>{(a) => <><div className="p-4">{a.chain.intact ? <Alert tone="good">The record is complete. Each of the {a.chain.entries} entries is linked to the one before, so a change would show.</Alert> : <Alert tone="bad" live>The record does not match its checksums from entry {a.chain.broken_at}. Contact support.</Alert>}</div><DataTable caption="Every action in this negotiation, newest first" rows={a.entries} rowKey={(e) => String(e.id)} columns={[{ key: "t", header: "Time", cell: (e) => <span className="whitespace-nowrap">{date(e.at, true)}</span> }, { key: "w", header: "Who", cell: (e) => sentence(e.actor.replace("agent:", "")) }, { key: "s", header: "What", rowHeader: true, cell: (e) => <span className="font-normal">{e.summary}</span> }, { key: "d", header: "Decision", cell: (e) => (e.decision ? <Badge tone={e.decision === "deny" ? "bad" : e.decision === "allow" ? "good" : "warn"}>{sentence(e.decision)}</Badge> : null) }]} /></>}</Load>;
}

function Results({ n }: { n: Negotiation }) {
  const state = useApi<Metrics>(`/negotiations/${n.id}/analytics`);
  const router = useRouter();
  const a = useAction();
  return <Load state={state}>{(m) => {
    const series = m.threads.filter((t) => t.otd_history.length > 1).slice(0, 3).map((t) => ({ name: t.dealer, points: t.otd_history.map((h) => ({ x: new Date(h.at).getTime(), y: Number(h.otd) })) }));
    return (
      <div className="space-y-2">
        {series.length > 0 && <div className="p-4"><LineChart step caption="Written out-the-door quotes over time" xLabel="On" formatX={(x) => (Date.now() - x < 86_400_000 ? date(new Date(x).toISOString(), true) : shortDate(x))} series={series} /></div>}
        <ThreadMetricsTable m={m} /><Savings m={m} />
        <div className="space-y-3 p-4"><ErrorNote error={a.error} /><Button variant="secondary" busy={a.busy === "report"} onClick={() => a.run("report", async () => router.push(`/reports/${(await post<Report>(`/negotiations/${n.id}/reports`)).id}`))}>Create a report</Button></div>
      </div>
    );
  }}</Load>;
}

function Tabs({ tabs, value, onChange }: { tabs: { id: string; label: string; note?: string; flag?: boolean }[]; value: string; onChange: (id: string) => void }) {
  const key = (e: KeyboardEvent) => {
    const i = tabs.findIndex((t) => t.id === value);
    const next = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : null;
    if (next === null) return;
    e.preventDefault();
    const t = tabs[(next + tabs.length) % tabs.length]!;
    onChange(t.id);
    document.getElementById(`tab-${t.id}`)?.focus();
  };
  return (
    <div role="tablist" aria-label="Sections" className="flex overflow-x-auto border-b border-line">
      {tabs.map((t) => <button key={t.id} id={`tab-${t.id}`} type="button" role="tab" aria-selected={t.id === value} aria-controls="tab-panel" tabIndex={t.id === value ? 0 : -1} onKeyDown={key} onClick={() => onChange(t.id)} className={cx("shrink-0 border-b-2 px-4 py-3 text-left whitespace-nowrap -outline-offset-2", t.id === value ? "border-accent" : "border-transparent text-muted hover:text-ink")}><span className="flex items-center gap-2 font-medium">{t.label}{t.flag && <><span aria-hidden className="size-2 rounded-full bg-warn" /><span className="sr-only">needs you</span></>}</span>{t.note && <span className="num block text-sm">{t.note}</span>}</button>)}
    </div>
  );
}

const needsYou = (t: Thread) => t.messages.some((m) => ["pending_approval", "ready_to_send"].includes(m.status)) || t.status === "offer_acceptable";

function Detail({ n, set, reload }: { n: Negotiation; set: (n: Negotiation) => void; reload: () => Promise<unknown> }) {
  const a = useAction();
  const [tab, setTab] = useState(n.threads[0]?.id ?? "results");
  const [dialog, setDialog] = useState<"limits" | "finish" | null>(null);
  const act = (name: string) => a.run(name, async () => set(await post<Negotiation>(`/negotiations/${n.id}/${name}`)));
  const thread = n.threads.find((t) => t.id === tab);
  const brief = n.strategy.briefing;
  const open = !["completed", "cancelled"].includes(n.status);
  return (
    <>
      <PageHeader title={n.title} intro={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={n.status} />{n.is_simulated && <DemoTag>Simulated</DemoTag>}<span>{MODES[n.mode]}. Ends {date(n.expires_at)}.</span></span>} actions={<>
        {n.status === "draft" && <Button busy={a.busy === "start"} onClick={() => act("start")}>Start negotiation</Button>}
        {n.status === "paused" && <Button busy={a.busy === "start"} onClick={() => act("start")}>Resume</Button>}
        {n.status === "active" && <Button variant="secondary" busy={a.busy === "pause"} onClick={() => act("pause")}>Pause</Button>}
        {open && <Button variant="secondary" onClick={() => setDialog("limits")}>Change limits</Button>}
        {["active", "paused", "expired"].includes(n.status) && <Button variant="secondary" onClick={() => setDialog("finish")}>Finish</Button>}
        {open && <Button variant="danger" busy={a.busy === "cancel"} onClick={() => act("cancel")}>Cancel negotiation</Button>}
      </>} />
      <div className="mb-4 empty:hidden"><ErrorNote error={a.error} /></div>
      {n.status === "expired" && <div className="mb-4"><Alert tone="warn">The end date has passed, so nothing more is sent. Change the limits to extend it.</Alert></div>}
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <section aria-label="Dealerships and results" className="min-w-0 rounded-lg border border-line bg-surface">
          <Tabs value={tab} onChange={setTab} tabs={[...n.threads.map((t) => ({ id: t.id, label: t.dealership.name, note: money(t.current_otd, { empty: "No quote yet" }), flag: needsYou(t) })), { id: "results", label: "Results", note: "Savings" }, { id: "audit", label: "Record", note: "Every action" }]} />
          <div role="tabpanel" id="tab-panel" aria-labelledby={`tab-${tab}`} tabIndex={0} className={thread ? "p-4" : ""}>
            {thread && <ThreadView key={thread.id} n={n} t={thread} reload={reload} />}
            {tab === "results" && <Results n={n} />}
            {tab === "audit" && <Audit id={n.id} />}
          </div>
        </section>
        <div className="min-w-0 space-y-6">
          <Panel title="Your limits">
            <dl className="space-y-2">{([["Target", money(n.target_otd)], ["Maximum", money(n.max_otd)], ["Dealer fees", n.max_total_fees ? `Up to ${money(n.max_total_fees)}` : "No separate limit"], ["Messages", `${n.communications_used} of ${n.max_communications} used`], ["Channels", n.authorized_channels.map((c) => sentence(String(c))).join(", ")], ...(n.acceptable_configurations.length ? [["Trims", n.acceptable_configurations.join(", ")]] : [])] as [string, string][]).map(([k, v]) => <div key={k} className="flex justify-between gap-4"><dt className="text-muted">{k}</dt><dd className="num text-right font-medium">{v}</dd></div>)}</dl>
            <p className="mt-3 border-t border-line pt-3 text-sm text-muted">DealerDefense cannot accept a deal, sign, pay or apply for credit. Those are yours alone.</p>
          </Panel>
          <Panel title="Briefing" actions={open && <Button variant="quiet" busy={a.busy === "brief"} onClick={() => a.run("brief", async () => { await post(`/negotiations/${n.id}/briefing`); await reload(); })}>{brief ? "Refresh" : "Prepare"}</Button>}>
            {brief ? <><p className="whitespace-pre-line">{brief.text}</p><p className="mt-3 text-sm text-muted">{brief.method === "claude" ? "Written by Claude" : "Written by the rules engine"}, {date(brief.at, true)}. {brief.note}</p></> : <p className="text-muted">A short summary of the market position and the order to negotiate in.</p>}
          </Panel>
          <Panel title="Before you sign"><p>Upload the purchase agreement and compare it with the written quote.</p><p className="mt-2"><Link className="link" href={`/documents?negotiation=${n.id}`}>Check a document</Link></p></Panel>
        </div>
      </div>
      {dialog === "limits" && <EditLimits n={n} onClose={() => setDialog(null)} onSaved={set} />}
      {dialog === "finish" && <Finish n={n} onClose={() => setDialog(null)} onSaved={set} />}
    </>
  );
}

export default function Page() {
  const { id } = useParams<{ id: string }>();
  const state = useApi<Negotiation>(`/negotiations/${id}`, { refreshInterval: (d) => (d?.status === "active" ? 4000 : 0) });
  return <Load state={state}>{(n) => <Detail n={n} set={(x) => void state.mutate(x, { revalidate: true })} reload={() => state.mutate()} />}</Load>;
}
