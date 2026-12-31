import { expect, type Page } from "@playwright/test";
import { at, call } from "./helpers.ts";

type Row = { id: string; price: string | null; dealership?: { id: string } };
type Neg = { id: string; threads: { id: string; dealership: { id: string }; messages: { id: string; status: string; direction: string }[] }[] };

/** Fills an account through the API, so page tests start from realistic screens. */
export async function populate(page: Page) {
  await call(page, "PATCH", "/account", { state: "IL", zip_code: "60601" });
  const found = await call<{ listings: Row[] }>(page, "POST", "/vehicles/search", { make: "Honda", zip_code: "60601", radius: 500 });
  const car = found.body.listings[0]!;
  await call(page, "POST", "/saved-vehicles", { listing_id: car.id });
  await call(page, "POST", "/saved-searches", { name: "Honda nearby", criteria: { make: "Honda", zip_code: "60601", radius: 100 }, monitor: false });
  const price = await call<{ id: string }>(page, "POST", "/pricing/analyses", { listing_id: car.id, otd: { vehicle_price: car.price ?? "25000", state: "IL", doc_fee: "367", charges: [{ label: "Nitrogen tires", amount: "299", kind: "product" }] } });
  expect(price.status).toBe(201);
  const dealers = await call<{ dealership: { id: string; is_demo: boolean } }[]>(page, "GET", "/dealerships?make=Honda&radius=500");
  const limits = await call<{ target_otd: string; max_otd: string }>(page, "POST", "/negotiations/suggest-limits", { listing_id: car.id });
  const neg = await call<Neg>(page, "POST", "/negotiations", {
    listing_id: car.id, mode: "approval_required", buyer_name: "Jordan Buyer", target_otd: limits.body.target_otd, max_otd: limits.body.max_otd, max_total_fees: null, acceptable_configurations: [], acceptable_fee_labels: [],
    max_communications: 20, expires_at: new Date(Date.now() + 14 * 86_400_000).toISOString(), dealers: dealers.body.filter((d) => d.dealership.is_demo).slice(0, 2).map((d) => ({ dealership_id: d.dealership.id, channel: "simulated" })),
  });
  expect(neg.status, JSON.stringify(neg.body)).toBe(201);
  const id = neg.body.id;
  await call(page, "POST", `/negotiations/${id}/start`);
  const read = async () => (await call<Neg>(page, "GET", `/negotiations/${id}`)).body;
  await expect.poll(async () => (await read()).threads.every((t) => t.messages.length > 0), { timeout: 30_000 }).toBe(true);
  for (const t of (await read()).threads) for (const m of t.messages) if (m.status === "pending_approval") await call(page, "POST", `/messages/${m.id}/approve`, {});
  await expect.poll(async () => (await read()).threads.every((t) => t.messages.some((m) => m.direction === "inbound") && t.messages.at(-1)!.direction === "outbound"), { timeout: 40_000 }).toBe(true);
  const thread = (await read()).threads[0]!;
  const token = ((await (await page.request.get(at(page, "/api/auth/me"))).json()) as { csrf_token: string }).csrf_token;
  const up = await page.request.post(at(page, "/api/documents"), { headers: { "X-CSRF-Token": token, Origin: new URL(page.url()).origin }, multipart: { doc_type: "purchase_agreement", negotiation_id: id, thread_id: thread.id, file: { name: "agreement.txt", mimeType: "text/plain", buffer: Buffer.from("PURCHASE AGREEMENT\nVehicle price: $58,000.00\nDocumentation fee: $367.00\nPaint protection package: $1,495.00\nVIN etching: $299.00\nSales tax: $4,200.00\nTotal out-the-door price: $64,361.00\nAPR: 9.9%\nTerm: 72 months\n") } } });
  const doc = ((await up.json()) as { id: string }).id;
  await expect.poll(async () => (await call<{ status: string }>(page, "GET", `/documents/${doc}`)).body.status, { timeout: 30_000 }).toBe("ready");
  await call(page, "POST", "/trade-ins", { vehicle: { year: 2017, make: "Toyota", model: "Camry", mileage: 84000, condition: "good", accident_history: "none", service_history: "partial" }, loan_balance: "9500", offers: [{ source: "Lakeside", kind: "dealer", amount: "12000", purchase_price_with_trade: "33500", purchase_price_without_trade: "31000" }, { source: "Online buyer", kind: "instant_offer", amount: "10800" }] });
  await call(page, "POST", "/profiles", { name: "Family car", criteria: { makes: ["Honda"], budget_max: "38000", radius: 100 } });
  const report = await call<{ id: string }>(page, "POST", `/negotiations/${id}/reports`);
  return { car: car.id, negotiation: id, document: doc, report: report.body.id };
}

export const routes = (x: Awaited<ReturnType<typeof populate>>): [string, string][] => [
  ["dashboard", "/dashboard"], ["discover", "/discover"], ["vehicle", `/vehicles/${x.car}`], ["pricing", `/pricing?listing=${x.car}`], ["dealerships", "/dealerships?make=Honda"], ["negotiations", "/negotiations"], ["new", `/negotiations/new?listing=${x.car}`],
  ["negotiation", `/negotiations/${x.negotiation}`], ["documents", "/documents"], ["document", `/documents/${x.document}`], ["financing", "/financing"], ["trade-in", "/trade-in"], ["reports", "/reports"], ["report", `/reports/${x.report}`], ["settings", "/settings"], ["account", "/account"],
  ["home", "/"], ["privacy", "/privacy"], ["terms", "/terms"], ["missing", "/no-such-page"],
];
