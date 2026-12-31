import type { components } from "./api.gen";

export type S = components["schemas"];
export type Money = string;
export type Listing = S["ListingOut"];
export type Dealership = S["DealershipOut"];
export type SearchCriteria = S["SearchCriteria"];
export type SavedSearch = S["SavedSearchOut"];
export type SavedVehicle = S["SavedVehicleOut"];
export type Me = S["MeOut"] & { features: Record<string, boolean>; user: { preferences: { theme?: "dark" | "light" | "system"; desktop_notifications?: boolean } } };
export type NotificationItem = S["NotificationOut"];
export type SessionItem = S["SessionOut"];
export type PurchaseProfile = S["PurchaseProfileOut"];
export type DocumentSummary = S["DocumentSummary"];
export type NegotiationSummary = S["NegotiationSummary"];
export type Report = S["ReportOut"];
export type Plan = S["PlanOut"];
export type Scenario = S["ScenarioOut"];

// The server returns the shapes below as free-form JSON, so they are described here by hand.
export interface Vehicle { vin: string | null; year: number; make: string; model: string; trim: string | null; price: Money | null; msrp: Money | null; mileage: number | null; condition: string | null; is_demo: boolean }

export interface FindingData { code: string; severity: string; title: string; explanation: string; evidence: ({ quote: string; page?: number | null; section?: string | null } | string)[]; charge_class?: string | null; impact?: Money | null; question?: string | null; uncertain?: boolean }

export interface Market {
  verdict: string; headline: string; reasons: string[]; notes: string[]; steps: string[]; is_demo: boolean; sample_size: number;
  confidence: { level: "none" | "low" | "medium" | "high"; score: number; factors: { name: string; score: number; weight: number; detail: string }[] };
  estimate: Money | null; range_low: Money | null; range_high: Money | null;
  comparables: { id: string; price: Money; adjusted_price: Money; year: number; trim: string | null; mileage: number | null; dealer: string | null }[];
}
export interface VehicleDetail {
  listing: Listing; price_history: { at: string; price: Money; mileage: number | null; source: string }[]; accident_history: { status: string; text: string };
}
export interface PriceLine { label: string; amount: Money; group: string; formula: string; taxable: boolean; charge_class?: string | null }
export interface Calculation {
  lines: PriceLine[]; taxable_amount: Money; tax_rate: string | null; tax: Money | null; otd_price: Money; tax_included: boolean; down_payment: Money; balance_due: Money;
  trade_in: { allowance: Money; payoff: Money; equity: Money; negative_equity: Money }; optional_or_negotiable_total: Money; msrp_difference: Money | null; assumptions: string[]; formula: string; rules_version: string;
}
export interface PriceAnalysis { id: string; created_at: string; listing_id?: string | null; inputs: Record<string, unknown>; result: { calculation: Calculation; market: Market | null; findings: FindingData[] } }
export interface DealerRow {
  dealership: Dealership; editable: boolean; inventory_count: number; lowest_price: Money | null; highest_price: Money | null; configurations: string[]; inventory: Listing[];
  quote_count: number; best_quote_otd: Money | null; last_quote_at: string | null; reviews: { status: string; text: string };
}
export interface LineItem { code: string; label: string; amount: Money; charge_class: string; removable: boolean; explanation: string; question: string }
export type Quote = Omit<S["QuoteOut"], "line_items"> & { line_items: LineItem[] };
export type Message = Omit<S["MessageOut"], "policy" | "analysis"> & {
  policy: { codes?: string[]; reasons?: string[]; reason?: string; decision?: string; approved_by_user?: boolean; edited?: boolean };
  analysis: { processed?: boolean; method?: string; note?: string | null; sender_mismatch?: boolean; injection_signals?: string[]; findings?: FindingData[]; result?: { summary: string } };
};
export type Thread = Omit<S["ThreadOut"], "messages" | "quotes" | "last_analysis" | "outstanding_questions" | "dealer_claims" | "evidence"> & {
  messages: Message[]; quotes: Quote[]; outstanding_questions: string[]; dealer_claims: { claim: string; quote: string }[];
  evidence: { type: string; quote_id: string; otd_price: Money; at: string; simulated: boolean }[];
  last_analysis: { summary?: string; findings?: FindingData[]; injection_signals?: string[]; sender_mismatch?: boolean };
};
export type Negotiation = Omit<S["NegotiationOut"], "threads" | "vehicle" | "strategy" | "acceptable_configurations" | "acceptable_fee_labels"> & {
  threads: Thread[]; vehicle: Vehicle; acceptable_configurations: string[]; acceptable_fee_labels: string[];
  strategy: { market?: Omit<Market, "comparables">; briefing?: { text: string; method: string; note: string | null; at: string } };
};
export interface ThreadMetrics {
  thread_id: string; dealer: string; status: string; is_simulated: boolean; advertised_price: Money | null; initial_otd: Money | null; final_otd: Money | null; quotes: number;
  otd_history: { at: string; otd: Money }[]; removed_addons: string[]; messages_sent: number; replies: number; negotiated_total: Money | null; avoided_optional_charges: Money | null; reduced_fees: Money | null; negotiated_discount: Money | null;
}
export type SavingsKey = "advertised_discount" | "negotiated_discount" | "avoided_optional_charges" | "reduced_fees" | "negotiated_total" | "verified_purchase_savings" | "estimated_market_savings";
export interface Metrics {
  vehicle: string; status: string; is_simulated: boolean; threads: ThreadMetrics[]; best: ThreadMetrics | null; competing_offers: number; messages_sent: number; hours_elapsed: number | null;
  savings: Record<SavingsKey, Money | null>; definitions: Record<SavingsKey, string>; agreement: Record<string, unknown> | null;
}
export interface AuditEntry { id: number; at: string; actor: string; action: string; decision: string | null; summary: string; data: Record<string, unknown>; thread_id: string | null }
export interface AuditTrail { chain: { intact: boolean; entries: number; broken_at: number | null }; entries: AuditEntry[] }
export interface ReportDetail {
  id: string; title: string; created_at: string;
  data: { metrics: Metrics; timeline: { at: string; actor: string; action: string; summary: string; decision: string | null }[]; documents: { filename: string; type: string; findings: FindingData[]; comparison: { discrepancies?: Discrepancy[]; total_impact?: Money | null } }[]; negotiation: { id: string; title: string; mode: string; status: string; target_otd: Money; max_otd: Money; created_at: string }; generated_at: string };
}
export interface Discrepancy { field: string; expected: string; actual: string; impact: Money | null; worse_for_buyer: boolean; page: number | null; section: string | null; quote: string; explanation: string }
export type DocumentDetail = Omit<S["DocumentOut"], "extracted" | "findings" | "comparison"> & {
  extracted: {
    method?: string; note?: string | null; vin?: string | null; dealer_name?: string | null; vehicle_description?: string | null; fields?: Record<string, { value: string; page: number | null; quote: string }>;
    charges?: { label: string; amount: Money; page: number | null; section: string | null; charge_class: string; quote: string }[]; notable_terms?: { topic: string; summary: string; page: number | null; quote: string }[];
    derived?: { total_of_payments?: Money; total_contract_cost?: Money; finance_charge?: Money; implied_apr?: string | null };
  };
  findings: FindingData[];
  comparison: { status?: string; text?: string; discrepancies?: Discrepancy[]; matched?: string[]; total_impact?: Money | null; reference_is_simulated?: boolean };
};
export interface Dashboard {
  negotiations: NegotiationSummary[]; saved_vehicles: number; saved_searches: number; best_offers: Quote[]; actions: NotificationItem[];
  recent_replies: { id: string; negotiation_id: string; dealer: string; summary: string; at: string; is_simulated: boolean }[];
  document_alerts: { id: string; filename: string; high: number; discrepancies: number; status: string }[];
  savings: { negotiated: Money | null; verified: Money | null; simulated_negotiated: Money | null };
}
export interface FinanceResult {
  kind: "loan" | "lease" | "refinance" | "cash"; monthly_payment: Money; total_interest?: Money; total_cost: Money; amount_financed?: Money; warnings: string[]; assumptions: string[];
  schedule?: { month: number; balance: Money; interest?: Money; principal?: Money }[]; payment_check?: { text: string; quoted_payment: Money; calculated_payment: Money; implied_apr: string | null };
  residual_value?: Money; money_factor?: string; apr_equivalent?: string; monthly_depreciation?: Money; monthly_rent_charge?: Money; total_rent_charge?: Money; due_at_signing?: Money; acquisition_fee?: Money; disposition_fee?: Money; mileage_penalty?: Money; excess_miles?: number; effective_monthly_cost?: Money;
  current_payment?: Money; current_remaining_interest?: Money; lifetime_saving?: Money; cash_needed?: Money;
}
export interface FinanceComparison { scenarios: { label: string; inputs: Record<string, unknown>; result: FinanceResult }[]; ranking: string[]; notes: string[] }
export interface TradeResult {
  id: string; vehicle: { year: number | null; make: string | null; model: string | null; mileage: number; condition: string }; loan_balance: Money; created_at: string;
  result: { offers: { source: string; kind: string; amount: Money; effective_value: Money; price_shift: Money | null; equity: Money }[]; best_offer: { source: string; effective_value: Money } | null; loan_balance: Money; equity: Money | null; negative_equity: Money | null; market: Market | null; alerts: FindingData[]; notes: string[] };
}
export interface AppConfig { ai: boolean; email: boolean; inbound_email: boolean; inventory: boolean; real_inventory: boolean; demo_data: boolean; nhtsa: boolean; vehicle_history: boolean; billing: boolean; malware_scan: boolean; max_upload_mb: number }
export interface UsageRow { metric: string; label: string; used: number; limit: number | null }
export interface Billing { plan: string; status: string; source: string; current_period_end: string | null; cancel_at_period_end: boolean; can_manage: boolean }
export interface VinDecode { vin: string; check_digit_ok: boolean; clean_decode: boolean; messages: string[]; fields: Record<string, { value: string | null; level: string; source: string }> }
export interface Recall { campaign: string | null; component: string | null; summary: string | null; consequence: string | null; remedy: string | null; reported: string | null }
export interface Suggestion { target_otd: Money | null; max_otd: Money | null; basis: string; reasons: string[]; market: Omit<Market, "comparables"> }
