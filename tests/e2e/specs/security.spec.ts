import { expect, test } from "@playwright/test";
import { populate } from "../support/fixture.ts";
import { call, newEmail, register, signIn } from "../support/helpers.ts";

test("one buyer cannot reach another buyer's records", async ({ page, browser }) => {
  await register(page);
  const mine = await populate(page);
  const other = await browser.newContext();
  const stranger = await other.newPage();
  await register(stranger);
  for (const path of [`/negotiations/${mine.negotiation}`, `/documents/${mine.document}`, `/documents/${mine.document}/text`, `/documents/${mine.document}/file`, `/reports/${mine.report}`, `/negotiations/${mine.negotiation}/audit`]) {
    expect((await call(stranger, "GET", path)).status, path).toBe(404);
  }
  await stranger.goto(`/negotiations/${mine.negotiation}`);
  await expect(stranger.getByText("This does not exist, or it is not yours")).toBeVisible();
  expect((await call(stranger, "GET", "/admin/overview")).status).toBe(403);
  await stranger.goto("/admin");
  await expect(stranger.getByText("This page is for administrators")).toBeVisible();
  await other.close();
});

test("pages need a session, and changes need the CSRF token", async ({ page, request }) => {
  expect((await request.get("/api/negotiations")).status()).toBe(401);
  await page.goto("/negotiations");
  await expect(page).toHaveURL(/\/login\?next=%2Fnegotiations/);
  await page.goto("/register");
  await register(page);
  const forged = await page.request.post("/api/saved-searches", { data: { name: "x", criteria: {}, monitor: false }, headers: { Origin: "https://evil.example" } });
  expect(forged.status()).toBe(403);
});

test("a sign-in link cannot send someone to another site", async ({ page }) => {
  const email = await register(page, newEmail());
  await page.context().clearCookies();
  await page.goto("/login?next=https://evil.example/");
  await signIn(page, email);
  expect(new URL(page.url()).hostname).toBe("localhost");
});

test("pages carry a strict content policy and the session cookie is hidden from scripts", async ({ page }) => {
  const res = await page.goto("/login");
  const csp = res!.headers()["content-security-policy"] ?? "";
  expect(csp).toContain("'strict-dynamic'");
  expect(csp).not.toMatch(/script-src[^;]*unsafe-inline/);
  expect(csp).toContain("frame-ancestors 'none'");
  await page.goto("/register");
  await register(page);
  expect(await page.evaluate(() => document.cookie)).not.toContain("dd_session");
  const cookie = (await page.context().cookies()).find((c) => c.name.endsWith("dd_session"))!;
  expect(cookie).toMatchObject({ httpOnly: true, sameSite: "Lax" });
});

test("a dealer reply is shown as text, never run as a page", async ({ page }) => {
  await register(page);
  const x = await populate(page);
  await page.goto(`/vehicles/${x.car}`);
  await page.getByRole("link", { name: "Dealerships", exact: true }).click();
  const dealer = await call<{ dealership: { id: string }; id: string }>(page, "POST", "/dealerships", { name: "<img src=x onerror=window.hacked=1>", city: "Chicago", state: "IL", zip_code: "60601" });
  expect(dealer.status).toBe(201);
  await page.goto("/dealerships");
  await expect(page.getByText("<img src=x onerror=window.hacked=1>").first()).toBeVisible();
  expect(await page.evaluate(() => (window as unknown as { hacked?: number }).hacked)).toBeUndefined();
});
