"use client";
import { Alert, Badge, Button, Checkbox, DataTable, date, Dialog, integer, MoneyField, PageHeader, Panel, SelectField, sentence, Stat, TextField } from "@dealerdefense/shared-ui";
import { useState, type FormEvent } from "react";
import { ErrorNote, Load } from "@/components/common";
import { api, useApi } from "@/lib/api";
import { amount, formValues, int, useAction, useMe } from "@/lib/hooks";

interface Overview {
  users: { total: number; active_30d: number }; subscriptions: Record<string, number>; jobs: Record<string, number>; errors_24h: number;
  integrations: { name: string; configured: boolean; calls_24h: number; errors_24h: number; last_success: string | null; avg_ms: number }[];
  ai_usage_30d: { agent: string; model: string | null; calls: number; input_tokens: number; output_tokens: number }[];
}
interface AdminUser { id: string; email: string; role: string; is_active: boolean; verified: boolean; created_at: string; last_login_at: string | null; plan: string; subscription_source: string }
interface AdminPlan { code: string; name: string; description: string; monthly_price: string | null; stripe_price_id: string | null; limits: Record<string, number | null>; features: Record<string, boolean>; is_public: boolean }
interface Plans { plans: AdminPlan[]; metrics: Record<string, string>; features: Record<string, string> }
interface EventRow { id: string; at: string; kind: string; severity: string; user_id: string | null; detail: Record<string, unknown> }
interface ErrorRow { id: string; at: string; location: string; type: string; message: string; request_id: string | null }

const total = (o: Record<string, number>, keys: string[]) => keys.reduce((n, k) => n + (o[k] ?? 0), 0);

function Health() {
  const state = useApi<Overview>("/admin/overview", { refreshInterval: 30_000 });
  return <Load state={state}>{(o) => (
    <>
      <Panel title="Today"><dl className="grid grid-cols-2 gap-4 lg:grid-cols-5"><Stat label="Accounts" value={o.users.total} note={`${o.users.active_30d} active in 30 days`} /><Stat label="Paid plans" value={Object.entries(o.subscriptions).filter(([k]) => k !== "free").reduce((n, [, v]) => n + v, 0)} /><Stat label="Waiting jobs" value={total(o.jobs, ["queued", "running"])} /><Stat label="Failed jobs" value={o.jobs.failed ?? 0} tone={o.jobs.failed ? "warn" : "neutral"} /><Stat label="Errors in 24 hours" value={o.errors_24h} tone={o.errors_24h ? "warn" : "neutral"} /></dl></Panel>
      <Panel title="Integrations" flush><DataTable caption="Integration health over 24 hours" rows={o.integrations} rowKey={(r) => r.name} columns={[
        { key: "n", header: "Service", rowHeader: true, cell: (r) => sentence(r.name) },
        { key: "s", header: "State", cell: (r) => !r.configured ? <Badge>Not configured</Badge> : r.errors_24h && r.errors_24h === r.calls_24h ? <Badge tone="bad">Failing</Badge> : r.errors_24h ? <Badge tone="warn">Some errors</Badge> : r.calls_24h ? <Badge tone="good">Working</Badge> : <Badge tone="accent">Configured, not used yet</Badge> },
        { key: "c", header: "Calls", align: "right", cell: (r) => integer(r.calls_24h) }, { key: "e", header: "Errors", align: "right", cell: (r) => integer(r.errors_24h) }, { key: "m", header: "Average", align: "right", cell: (r) => (r.calls_24h ? `${integer(r.avg_ms)} ms` : "None") }, { key: "l", header: "Last success", cell: (r) => (r.last_success ? date(r.last_success, true) : "None") },
      ]} /></Panel>
      <Panel title="Claude usage, 30 days" flush>{o.ai_usage_30d.length ? <DataTable caption="Claude usage by agent" rows={o.ai_usage_30d} rowKey={(r) => `${r.agent}${r.model}`} columns={[{ key: "a", header: "Agent", rowHeader: true, cell: (r) => sentence(r.agent) }, { key: "m", header: "Model", cell: (r) => r.model }, { key: "c", header: "Calls", align: "right", cell: (r) => integer(r.calls) }, { key: "i", header: "Input tokens", align: "right", cell: (r) => integer(r.input_tokens) }, { key: "o", header: "Output tokens", align: "right", cell: (r) => integer(r.output_tokens) }]} /> : <p className="p-4 text-muted">No calls yet.</p>}</Panel>
    </>
  )}</Load>;
}

function Users() {
  const me = useMe().data!;
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const state = useApi<AdminUser[]>(`/admin/users?q=${encodeURIComponent(q)}&offset=${offset}`, { keepPreviousData: true });
  const plans = useApi<Plans>("/admin/plans");
  const a = useAction();
  const change = (u: AdminUser, body: Record<string, unknown>) => a.run(u.id, async () => { await api(`/admin/users/${u.id}`, { method: "PATCH", body }); await state.mutate(); });
  return (
    <Panel title="Users" flush>
      <div className="space-y-3 p-4"><TextField label="Search by email" type="search" value={q} onChange={(e) => { setQ(e.target.value); setOffset(0); }} className="max-w-sm" /><ErrorNote error={a.error} /></div>
      <Load state={state}>{(rows) => <><DataTable caption="Users" rows={rows} rowKey={(u) => u.id} columns={[
        { key: "e", header: "Email", rowHeader: true, cell: (u) => <>{u.email}<span className="block text-sm font-normal text-muted">Joined {date(u.created_at)}{u.verified ? "" : ", email not verified"}</span></> },
        { key: "p", header: "Plan", cell: (u) => <SelectField label={`Plan for ${u.email}`} hideLabel value={u.plan} disabled={u.subscription_source === "stripe"} onChange={(e) => change(u, { plan: e.target.value })}>{(plans.data?.plans ?? [{ code: u.plan, name: u.plan }]).map((p) => <option key={p.code} value={p.code}>{p.name}</option>)}</SelectField> },
        { key: "r", header: "Role", cell: (u) => <SelectField label={`Role of ${u.email}`} hideLabel value={u.role} disabled={u.id === me.user.id} onChange={(e) => change(u, { role: e.target.value })}><option value="user">User</option><option value="admin">Administrator</option></SelectField> },
        { key: "l", header: "Last sign-in", cell: (u) => (u.last_login_at ? date(u.last_login_at, true) : "Never") },
        { key: "a", header: "Access", cell: (u) => <Button variant={u.is_active ? "danger" : "secondary"} disabled={u.id === me.user.id} busy={a.busy === u.id} onClick={() => change(u, { is_active: !u.is_active })}>{u.is_active ? "Suspend" : "Restore"}</Button> },
      ]} /><div className="flex gap-2 border-t border-line p-4"><Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(offset - 50)}>Previous</Button><Button variant="secondary" disabled={rows.length < 50} onClick={() => setOffset(offset + 50)}>Next</Button></div></>}</Load>
    </Panel>
  );
}

function EditPlan({ p, all, onClose, onSaved }: { p: AdminPlan; all: Plans; onClose: () => void; onSaved: () => Promise<unknown> }) {
  const a = useAction();
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void a.run("save", async () => {
      await api(`/admin/plans/${p.code}`, { method: "PATCH", body: { name: v.name, description: v.description, ...(p.code !== "free" ? { monthly_price: amount(v.monthly_price), stripe_price_id: v.stripe_price_id || null } : {}), is_public: v.is_public === "on", limits: Object.fromEntries(Object.keys(all.metrics).map((k) => [k, int(v[`l_${k}`])])), features: Object.fromEntries(Object.keys(all.features).map((k) => [k, v[`f_${k}`] === "on"])) } });
      await onSaved();
      onClose();
    });
  };
  return <Dialog open wide onClose={onClose} title={`Edit ${p.name}`}><form onSubmit={submit} className="space-y-5"><div className="grid gap-3 sm:grid-cols-2"><TextField label="Name" name="name" required defaultValue={p.name} /><TextField label="Description" name="description" defaultValue={p.description} />{p.code !== "free" && <><MoneyField label="Monthly price shown" name="monthly_price" defaultValue={p.monthly_price ?? ""} hint="Stripe charges the amount set on its price" /><TextField label="Stripe price ID" name="stripe_price_id" defaultValue={p.stripe_price_id ?? ""} placeholder="price_" /></>}</div><fieldset><legend className="mb-2 font-medium">Limits, empty for unlimited</legend><div className="grid grid-cols-2 gap-3 sm:grid-cols-3">{Object.entries(all.metrics).map(([k, l]) => <TextField key={k} label={l} name={`l_${k}`} type="number" min={0} defaultValue={p.limits[k] ?? ""} />)}</div></fieldset><fieldset><legend className="mb-2 font-medium">Features</legend><div className="grid gap-2 sm:grid-cols-2">{Object.entries(all.features).map(([k, l]) => <Checkbox key={k} name={`f_${k}`} label={l} defaultChecked={p.features[k]} />)}</div></fieldset><Checkbox name="is_public" label="Show this plan to users" defaultChecked={p.is_public} /><ErrorNote error={a.error} /><Button type="submit" busy={a.busy === "save"}>Save plan</Button></form></Dialog>;
}

function PlanList() {
  const state = useApi<Plans>("/admin/plans");
  const [edit, setEdit] = useState<AdminPlan | null>(null);
  return <Panel title="Plans" flush><Load state={state}>{(d) => <><DataTable caption="Plans" rows={d.plans} rowKey={(p) => p.code} columns={[{ key: "n", header: "Plan", rowHeader: true, cell: (p) => p.name }, { key: "p", header: "Monthly price", align: "right", cell: (p) => (p.code === "free" ? "Free" : p.monthly_price ? `$${p.monthly_price}` : "Not set") }, { key: "s", header: "Stripe price", cell: (p) => (p.stripe_price_id ? "Linked" : p.code === "free" ? "Not needed" : <Badge tone="warn">Missing</Badge>) }, { key: "e", header: "", cell: (p) => <Button variant="quiet" onClick={() => setEdit(p)}>Edit<span className="sr-only"> {p.name}</span></Button> }]} />{edit && <EditPlan p={edit} all={d} onClose={() => setEdit(null)} onSaved={() => state.mutate()} />}</>}</Load></Panel>;
}

function Switches() {
  const flags = useApi<{ key: string; description: string; enabled: boolean }[]>("/admin/flags");
  const settings = useApi<{ key: string; value: { text?: string } }[]>("/admin/settings");
  const a = useAction();
  const [saved, setSaved] = useState(false);
  const announce = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); const text = formValues(e.currentTarget).text ?? ""; setSaved(false); void a.run("text", async () => { await api("/admin/settings/announcement", { method: "PUT", body: { value: { text } } }); setSaved(true); }); };
  return (
    <Panel title="Switches and announcement">
      <div className="space-y-4">
        <ErrorNote error={a.error} />
        <Load state={flags}>{(rows) => <>{rows.map((f) => <Checkbox key={f.key} label={f.description} checked={f.enabled} disabled={a.busy === f.key} onChange={(e) => { const enabled = e.target.checked; void a.run(f.key, async () => { await api(`/admin/flags/${f.key}`, { method: "PUT", body: { enabled } }); await flags.mutate(); }); }} />)}</>}</Load>
        <Load state={settings}>{(rows) => <form onSubmit={announce} className="space-y-3 border-t border-line pt-4"><TextField label="Announcement shown to everyone signed in" name="text" maxLength={300} defaultValue={rows.find((r) => r.key === "announcement")?.value.text ?? ""} hint="Leave empty to remove it" />{saved && <Alert tone="good" live>Saved.</Alert>}<Button type="submit" variant="secondary" busy={a.busy === "text"}>Save announcement</Button></form>}</Load>
      </div>
    </Panel>
  );
}

function Logs() {
  const events = useApi<EventRow[]>("/admin/security-events");
  const errors = useApi<ErrorRow[]>("/admin/errors");
  return (
    <>
      <Panel title="Security events" flush><Load state={events}>{(rows) => rows.length ? <div className="max-h-[32rem] overflow-y-auto"><DataTable caption="Security events" rows={rows} rowKey={(e) => String(e.id)} columns={[{ key: "t", header: "Time", cell: (e) => <span className="whitespace-nowrap">{date(e.at, true)}</span> }, { key: "k", header: "Event", rowHeader: true, cell: (e) => sentence(e.kind) }, { key: "s", header: "Level", cell: (e) => <Badge tone={e.severity === "critical" ? "bad" : e.severity === "warning" ? "warn" : "neutral"}>{sentence(e.severity)}</Badge> }, { key: "d", header: "Detail", cell: (e) => <span className="text-sm break-all text-muted">{Object.entries(e.detail).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(", ")}</span> }]} /></div> : <p className="p-4 text-muted">None recorded.</p>}</Load></Panel>
      <Panel title="Errors" flush><Load state={errors}>{(rows) => rows.length ? <DataTable caption="Application errors" rows={rows} rowKey={(e) => String(e.id)} columns={[{ key: "t", header: "Time", cell: (e) => <span className="whitespace-nowrap">{date(e.at, true)}</span> }, { key: "w", header: "Where", rowHeader: true, cell: (e) => e.location }, { key: "m", header: "Error", cell: (e) => <>{e.type}<span className="block text-sm text-muted">{e.message}</span></> }, { key: "r", header: "Request", cell: (e) => <span className="text-sm">{e.request_id}</span> }]} /> : <p className="p-4 text-muted">None recorded.</p>}</Load></Panel>
    </>
  );
}

export default function Page() {
  const me = useMe().data!;
  if (me.user.role !== "admin") return <Alert tone="bad" title="This page is for administrators">Your account does not have access.</Alert>;
  return <><PageHeader title="Administration" /><div className="space-y-6"><Health /><Users /><PlanList /><Switches /><Logs /></div></>;
}
