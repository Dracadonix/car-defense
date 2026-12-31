"use client";
import { Alert, Badge, Button, buttonClass, date, Dialog, money, PageHeader, Panel, sentence, TextField } from "@dealerdefense/shared-ui";
import type { Billing, Plan, SessionItem, UsageRow } from "@dealerdefense/shared-types";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ErrorNote, Load } from "@/components/common";
import { api, post, useApi } from "@/lib/api";
import { device } from "@/lib/device";
import { formValues, useAction, useConfig, useMe } from "@/lib/hooks";

const LIMITS: Record<string, string> = { vehicle_searches: "vehicle searches a month", price_analyses: "price checks a month", document_analyses: "document checks a month", ai_actions: "Claude steps a month", active_negotiations: "active negotiations", dealers_per_negotiation: "dealerships per negotiation", monitored_searches: "searches watched for you" };
const FEATURES: Record<string, string> = { bounded_autonomy: "Bounded autonomous negotiation", advanced_reports: "PDF and CSV reports" };

function Plans({ billing }: { billing: Billing }) {
  const plans = useApi<Plan[]>("/plans");
  const config = useConfig();
  const a = useAction();
  const go = (name: string, path: string, body?: unknown) => a.run(name, async () => { window.location.assign((await post<{ url: string }>(path, body)).url); });
  return (
    <Panel title="Plan" actions={billing.can_manage && <Button variant="secondary" busy={a.busy === "portal"} onClick={() => go("portal", "/billing/portal")}>Manage billing</Button>}>
      <div className="space-y-4">
        {billing.cancel_at_period_end && <Alert tone="warn">Your plan ends on {date(billing.current_period_end)}.</Alert>}
        {billing.status === "past_due" && <Alert tone="bad">Your last payment failed. Update your card under Manage billing.</Alert>}
        {config && !config.billing && <Alert tone="neutral">Payments are not set up on this server, so plans cannot be bought here yet.</Alert>}
        <ErrorNote error={a.error} />
        <Load state={plans}>{(rows) => (
          <div className="grid gap-px overflow-hidden rounded-md border border-line bg-line md:grid-cols-3">
            {rows.map((p) => {
              const mine = p.code === billing.plan;
              const limits = p.limits as Record<string, number | null>;
              return (
                <section key={p.code} aria-label={p.name} className={mine ? "bg-accent-soft p-4" : "bg-surface p-4"}>
                  <div className="flex items-center justify-between gap-2"><h3 className="text-lg">{p.name}</h3>{mine && <Badge tone="accent">Your plan</Badge>}</div>
                  <p className="num mt-1 font-head text-2xl font-semibold">{p.code === "free" ? "Free" : p.monthly_price ? `${money(p.monthly_price, { cents: true })} a month` : "Price not set"}</p>
                  <p className="mt-1 text-muted">{p.description}</p>
                  <ul className="mt-3 space-y-1 text-[0.95rem]">{Object.entries(LIMITS).filter(([k]) => limits[k] !== 0).map(([k, l]) => <li key={k}>{limits[k] === null || limits[k] === undefined ? "Unlimited" : limits[k]} {limits[k] === 1 ? l.replace(/s( |$)/, "$1") : l}</li>)}{Object.entries(FEATURES).filter(([k]) => p.features[k]).map(([k, l]) => <li key={k} className="font-medium">{l}</li>)}</ul>
                  {!mine && p.code !== "free" && p.available && <Button className="mt-4 w-full" busy={a.busy === p.code} onClick={() => (billing.can_manage && billing.source === "stripe" ? go(p.code, "/billing/portal") : go(p.code, "/billing/checkout", { plan: p.code }))}>Choose {p.name}</Button>}
                </section>
              );
            })}
          </div>
        )}</Load>
        <p className="text-sm text-muted">Payments go through Stripe. DealerDefense never sees or stores your card number.</p>
      </div>
    </Panel>
  );
}

function Usage() {
  const state = useApi<UsageRow[]>("/account/usage");
  return <Panel title="Used this month"><Load state={state}>{(rows) => <ul className="space-y-4">{rows.map((r) => <li key={r.metric}><div className="flex justify-between gap-4"><span>{r.label}</span><span className="num text-muted">{r.used} of {r.limit ?? "unlimited"}</span></div>{r.limit !== null && <div aria-hidden className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-raised"><div className={r.used >= r.limit ? "h-full bg-warn" : "h-full bg-accent-fill"} style={{ width: `${r.limit ? Math.min(100, (r.used / r.limit) * 100) : 100}%` }} /></div>}</li>)}</ul>}</Load></Panel>;
}

function Password() {
  const a = useAction();
  const [done, setDone] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    setDone(false);
    void a.run("pw", async () => { await post("/account/password", { current_password: v.current, new_password: v.next }); form.current?.reset(); setDone(true); });
  };
  return <Panel title="Password"><form ref={form} onSubmit={submit} className="space-y-3"><TextField label="Current password" name="current" type="password" autoComplete="current-password" required /><TextField label="New password" name="next" type="password" autoComplete="new-password" minLength={12} required hint="At least 12 characters. Your other devices are signed out." /><ErrorNote error={a.error} />{done && <Alert tone="good" live>Your password is changed.</Alert>}<Button type="submit" busy={a.busy === "pw"}>Change password</Button></form></Panel>;
}

function Sessions() {
  const state = useApi<SessionItem[]>("/account/sessions");
  const a = useAction();
  return <Panel title="Signed-in devices" flush>{a.error && <div className="p-4"><ErrorNote error={a.error} /></div>}<Load state={state}>{(rows) => <ul className="divide-y divide-line">{rows.map((s) => <li key={s.id} className="flex items-center justify-between gap-4 px-4 py-3"><div className="min-w-0"><p className="font-medium" title={s.client}>{device(s.client)} {s.current && <Badge tone="good">This device</Badge>}</p><p className="text-sm text-muted">Last used {date(s.last_seen_at, true)}</p></div>{!s.current && <Button variant="quiet" busy={a.busy === s.id} onClick={() => a.run(s.id, async () => { await api(`/account/sessions/${s.id}`, { method: "DELETE" }); await state.mutate(); })}>Sign out</Button>}</li>)}</ul>}</Load></Panel>;
}

function DeleteAccount() {
  const [open, setOpen] = useState(false);
  const a = useAction();
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void a.run("delete", async () => { await post("/account/delete", { password: v.password, confirm: v.confirm }); window.location.assign("/"); });
  };
  return (
    <Panel title="Your data">
      <p>Download everything DealerDefense holds about you, or delete it.</p>
      <div className="mt-3 flex flex-wrap gap-2"><a className={buttonClass("secondary")} href="/api/account/export" download>Download my data</a><Button variant="danger" onClick={() => setOpen(true)}>Delete account</Button></div>
      <Dialog open={open} onClose={() => setOpen(false)} title="Delete your account"><form onSubmit={submit} className="space-y-4"><p>This removes your account, negotiations, documents and reports. It cannot be undone, and messages already sent to dealerships cannot be recalled.</p><TextField label="Password" name="password" type="password" autoComplete="current-password" required /><TextField label="Type DELETE to confirm" name="confirm" pattern="DELETE" required autoComplete="off" /><ErrorNote error={a.error} /><Button type="submit" variant="danger" busy={a.busy === "delete"}>Delete everything</Button></form></Dialog>
    </Panel>
  );
}

export default function Page() {
  const me = useMe().data!;
  const billing = useApi<Billing>("/billing");
  const [result, setResult] = useState<string | null>(null);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- the address bar is only readable after mounting
  useEffect(() => setResult(new URLSearchParams(window.location.search).get("billing")), []);
  return (
    <>
      <PageHeader title="Account and plan" intro={`${me.user.email}, member since ${date(me.user.created_at)}${me.user.role === "admin" ? `, ${sentence(me.user.role).toLowerCase()}` : ""}`} />
      <div className="space-y-6">
        {result === "success" && <Alert tone="good" live>Thank you. Your plan changes as soon as Stripe confirms the payment, usually within a minute.</Alert>}
        {result === "cancelled" && <Alert tone="neutral" live>Checkout was cancelled. Nothing was charged.</Alert>}
        <Load state={billing}>{(b) => <Plans billing={b} />}</Load>
        <div className="grid items-start gap-6 xl:grid-cols-2"><Usage /><Password /><Sessions /><DeleteAccount /></div>
      </div>
    </>
  );
}
