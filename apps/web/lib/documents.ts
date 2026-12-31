import { sentence } from "@dealerdefense/shared-ui";

export const DOC_TYPES: [string, string][] = [
  ["purchase_agreement", "Purchase agreement"], ["buyers_order", "Buyer's order"], ["financing_disclosure", "Financing disclosure"], ["lease_agreement", "Lease agreement"], ["dealer_quote", "Dealer quote"], ["window_sticker", "Window sticker"],
  ["vehicle_listing", "Vehicle listing"], ["trade_in_offer", "Trade-in offer"], ["warranty", "Warranty or service contract"], ["email", "Email conversation"], ["text_messages", "Text messages"], ["other", "Something else"],
];
export const docType = (v: string) => DOC_TYPES.find(([k]) => k === v)?.[1] ?? sentence(v);

const RATES = new Set(["apr", "money_factor", "tax_rate"]);
const PLAIN = new Set(["term_months", "mileage", "allowed_miles_per_year", "odometer"]);
export const FIELDS: Record<string, string> = { otd_price: "Out-the-door price", apr: "APR", term_months: "Term in months", trade_in_value: "Trade-in value", trade_in_payoff: "Trade-in payoff" };
export const fieldName = (k: string) => FIELDS[k] ?? sentence(k);
export function fieldValue(k: string, v: string): string {
  const n = Number(v);
  if (v === "" || !Number.isFinite(n)) return v;
  if (k === "apr") return `${n.toFixed(2)}%`;
  if (RATES.has(k)) return v;
  if (PLAIN.has(k)) return n.toLocaleString("en-US");
  return n.toLocaleString("en-US", { style: "currency", currency: "USD" });
}
