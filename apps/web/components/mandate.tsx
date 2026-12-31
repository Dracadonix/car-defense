"use client";
import { Alert, Checkbox, MoneyField, RadioCards, TextArea, TextField } from "@dealerdefense/shared-ui";
import Link from "next/link";
import { amount, int, type FormValues } from "@/lib/hooks";

export type Mode = "observer" | "approval_required" | "bounded_autonomy";

export function ModePicker({ mode, setMode, canAuto }: { mode: Mode; setMode: (m: Mode) => void; canAuto: boolean }) {
  return (
    <RadioCards legend="How much should DealerDefense do?" name="mode" value={mode} onChange={setMode} options={[
      { value: "observer", label: "Observer", text: "Researches and drafts messages. Nothing is sent." },
      { value: "approval_required", label: "Approval required", text: "Prepares each message and waits for you to approve it." },
      { value: "bounded_autonomy", label: "Bounded autonomy", text: "Sends messages by itself while they stay inside your limits, and stops to ask when an offer nears your maximum.", disabled: !canAuto, note: canAuto ? undefined : "Part of the Pro plan" },
    ]} />
  );
}

const inDays = (n: number) => {
  const d = new Date(Date.now() + n * 86_400_000);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
};
const list = (v: string | undefined) => (v ?? "").split(/[\n,]/).map((x) => x.trim()).filter(Boolean);

export interface LimitDefaults { target_otd?: string | null; max_otd?: string | null; max_total_fees?: string | null; acceptable_configurations?: string[]; acceptable_fee_labels?: string[]; max_communications?: number; expires_at?: string }

export function LimitFields({ d = {} }: { d?: LimitDefaults }) {
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <MoneyField label="Target out-the-door price" name="target_otd" required defaultValue={d.target_otd ?? ""} hint="The price your offers aim for." />
        <MoneyField label="Maximum out-the-door price" name="max_otd" required defaultValue={d.max_otd ?? ""} hint="Never told to a dealer, and never passed." />
        <TextField label="Most messages to send" name="max_communications" type="number" min={1} max={200} required defaultValue={d.max_communications ?? 20} hint="Across all dealerships" />
        <TextField label="Stop on" name="expires_at" type="date" required min={inDays(1)} max={inDays(89)} defaultValue={d.expires_at && new Date(d.expires_at) > new Date() ? d.expires_at.slice(0, 10) : inDays(14)} />
      </div>
      <details open={Boolean(d.max_total_fees || d.acceptable_configurations?.length || d.acceptable_fee_labels?.length)}>
        <summary className="link w-fit">Fees and trims you accept</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <MoneyField label="Most dealer fees in total" name="max_total_fees" defaultValue={d.max_total_fees ?? ""} hint="Leave empty for no separate limit" />
          <TextArea label="Trims you accept" name="acceptable_configurations" rows={2} defaultValue={d.acceptable_configurations?.join(", ") ?? ""} hint="Separate with commas. Empty accepts any trim." />
          <TextArea label="Extras you want to keep" name="acceptable_fee_labels" rows={2} className="sm:col-span-2" defaultValue={d.acceptable_fee_labels?.join(", ") ?? ""} hint="Named as in the quote, such as window tint. The agent will not ask to remove these." />
        </div>
      </details>
    </div>
  );
}

export const readLimits = (v: FormValues) => ({
  target_otd: amount(v.target_otd), max_otd: amount(v.max_otd), max_total_fees: amount(v.max_total_fees), max_communications: int(v.max_communications) ?? 20,
  // The end of the chosen day, on the buyer's clock.
  expires_at: new Date(`${v.expires_at}T23:59:00`).toISOString(), acceptable_configurations: list(v.acceptable_configurations), acceptable_fee_labels: list(v.acceptable_fee_labels),
});

export function AutonomyConsent({ checked, onChange }: { checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <Alert tone="warn" title="Messages will go out without asking you first">
      <p className="mb-3">It may ask for prices, question fees, counteroffer below your maximum, and decline. It can never accept a deal, sign, pay, agree to a deposit, apply for credit or share your financial details. You can pause at any time. <Link className="link" href="/terms#agent">Read the details</Link></p>
      <Checkbox required checked={checked} onChange={(e) => onChange(e.target.checked)} label="I authorize messages within these limits" />
    </Alert>
  );
}
