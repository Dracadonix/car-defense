"use client";
import { Alert, Badge, Button, Checkbox, Panel, PageHeader, SelectField, setTheme, TextField, useTheme, type Theme } from "@dealerdefense/shared-ui";
import type { AppConfig } from "@dealerdefense/shared-types";
import { useState, type FormEvent } from "react";
import { ErrorNote, StateSelect } from "@/components/common";
import { Profiles } from "@/components/profiles";
import { api, refresh } from "@/lib/api";
import { useDesktop } from "@/lib/desktop";
import { formValues, int, useAction, useConfig, useMe } from "@/lib/hooks";

const SERVICES: [keyof AppConfig, string, string, string][] = [
  ["ai", "Claude", "Reads replies and documents, and writes messages.", "Not connected. A rules engine does this work instead."],
  ["real_inventory", "Dealer inventory", "Searches real dealer listings.", "Not connected. Add cars you find yourself."],
  ["nhtsa", "NHTSA", "Decodes VINs and lists safety recalls.", "Turned off."],
  ["email", "Email sending", "Sends your approved messages.", "Not connected. Copy each message and send it yourself."],
  ["inbound_email", "Email replies", "Adds dealer replies automatically.", "Not connected. Paste replies in yourself."],
  ["vehicle_history", "Vehicle history", "Shows accident and title records.", "Not connected. Get a report from a licensed provider."],
  ["malware_scan", "File scanning", "Scans uploads for malware.", "Not connected. Files are still checked by type and size."],
];

export default function Page() {
  const me = useMe().data!;
  const config = useConfig();
  const desktop = useDesktop();
  const theme = useTheme();
  const look = useAction();
  const form = useAction();
  const [saved, setSaved] = useState(false);
  const prefs = me.user.preferences;
  const savePrefs = (p: typeof prefs) => look.run("prefs", async () => { await api("/account", { method: "PATCH", body: { preferences: { theme: prefs.theme ?? theme, desktop_notifications: prefs.desktop_notifications ?? true, ...p } } }); await refresh("/auth/me"); });
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    setSaved(false);
    void form.run("save", async () => { await api("/account", { method: "PATCH", body: { full_name: v.full_name || null, state: v.state || null, zip_code: v.zip_code || null, document_retention_days: int(v.document_retention_days) } }); await refresh("/auth/me"); setSaved(true); });
  };
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid items-start gap-6 xl:grid-cols-2">
        <div className="min-w-0 space-y-6">
          <Panel title="About you">
            <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
              <TextField label="Name" name="full_name" autoComplete="name" maxLength={120} defaultValue={me.user.full_name ?? ""} className="sm:col-span-2" hint="Used to sign messages to dealerships" />
              <StateSelect name="state" defaultValue={me.user.state} hint="Sets tax and fee rules" /><TextField label="ZIP code" name="zip_code" inputMode="numeric" pattern="[0-9]{5}" autoComplete="postal-code" defaultValue={me.user.zip_code ?? ""} hint="Used to work out distance" />
              <SelectField label="Keep uploaded documents" name="document_retention_days" defaultValue={me.user.document_retention_days ?? ""} className="sm:col-span-2" hint="Applies to files you upload from now on."><option value="">Until I delete them</option><option value="30">30 days</option><option value="90">90 days</option><option value="365">1 year</option>{me.user.document_retention_days && ![30, 90, 365].includes(me.user.document_retention_days) ? <option value={me.user.document_retention_days}>{me.user.document_retention_days} days</option> : null}</SelectField>
              <div className="space-y-3 sm:col-span-2"><ErrorNote error={form.error} />{saved && <Alert tone="good" live>Your settings are saved.</Alert>}<Button type="submit" busy={form.busy === "save"}>Save</Button></div>
            </form>
          </Panel>
          <Panel title="Appearance">
            <SelectField label="Theme" value={prefs.theme ?? theme} onChange={(e) => { const t = e.target.value as Theme; setTheme(t); void savePrefs({ theme: t }); }}><option value="dark">Dark</option><option value="light">Light</option><option value="system">Match my device</option></SelectField>
            {desktop && <div className="mt-4 space-y-3"><Checkbox label="Show desktop notifications" hint="For dealer replies and messages that need your approval" checked={prefs.desktop_notifications ?? true} onChange={(e) => savePrefs({ desktop_notifications: e.target.checked })} /><Button variant="secondary" onClick={() => void desktop.openSettings()}>Desktop app settings</Button></div>}
            <div className="mt-3 empty:hidden"><ErrorNote error={look.error} /></div>
          </Panel>
        </div>
        <div className="min-w-0 space-y-6">
          <Profiles />
          <Panel title="Connected services" flush>
            <ul className="divide-y divide-line">{config && SERVICES.map(([k, name, on, off]) => <li key={k} className="flex items-start justify-between gap-4 px-4 py-3"><div><p className="font-medium">{name}</p><p className="text-[0.95rem] text-muted">{config[k] ? on : off}</p></div><Badge tone={config[k] ? "good" : "neutral"}>{config[k] ? "On" : "Off"}</Badge></li>)}</ul>
            <p className="border-t border-line p-4 text-sm text-muted">These are set by whoever runs this server.</p>
          </Panel>
        </div>
      </div>
    </>
  );
}
