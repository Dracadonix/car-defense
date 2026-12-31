"use client";
import { DataTable, DemoTag, money } from "@dealerdefense/shared-ui";
import type { Metrics, SavingsKey } from "@dealerdefense/shared-types";

const ROWS: [SavingsKey, string][] = [
  ["negotiated_discount", "Lower vehicle price"], ["avoided_optional_charges", "Optional charges removed"], ["reduced_fees", "Lower fees"], ["negotiated_total", "Negotiated in total"],
  ["verified_purchase_savings", "Verified by your purchase document"], ["advertised_discount", "Dealer's advertised discount"], ["estimated_market_savings", "Below the market estimate"],
];

export function Savings({ m }: { m: Metrics }) {
  return (
    <div>
      {m.is_simulated && <p className="px-4 pt-4"><DemoTag>Simulated</DemoTag> <span className="text-muted">These figures come from a simulated dealer and are not real savings.</span></p>}
      <DataTable caption="Savings by type" rows={ROWS} rowKey={([k]) => k} columns={[
        { key: "l", header: "Type", rowHeader: true, cell: ([k, label]) => <>{label}<span className="block text-sm font-normal text-muted">{m.definitions[k]}</span></> },
        { key: "v", header: "Amount", align: "right", cell: ([k]) => <span className={k === "negotiated_total" ? "font-semibold" : ""}>{money(m.savings[k], { empty: "Not known" })}</span> },
      ]} />
    </div>
  );
}

export function ThreadMetricsTable({ m }: { m: Metrics }) {
  return (
    <DataTable caption="Results by dealership" rows={m.threads} rowKey={(t) => t.thread_id} columns={[
      { key: "d", header: "Dealership", rowHeader: true, cell: (t) => <>{t.dealer} {t.is_simulated && <DemoTag>Simulated</DemoTag>}</> },
      { key: "a", header: "Advertised", align: "right", cell: (t) => money(t.advertised_price) }, { key: "i", header: "First quote", align: "right", cell: (t) => money(t.initial_otd, { empty: "None" }) },
      { key: "f", header: "Latest quote", align: "right", cell: (t) => <strong>{money(t.final_otd, { empty: "None" })}</strong> }, { key: "n", header: "Change", align: "right", cell: (t) => (Number(t.negotiated_total) ? money(-Number(t.negotiated_total)) : "None") },
      { key: "m", header: "Messages", align: "right", cell: (t) => `${t.messages_sent} sent, ${t.replies} back` }, { key: "r", header: "Extras removed", cell: (t) => t.removed_addons.join(", ") || "None" },
    ]} />
  );
}
