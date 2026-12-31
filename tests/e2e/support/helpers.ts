import { expect, type APIRequestContext, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

export const PASSWORD = "maple-anchor-violet-93";
export const newEmail = () => `buyer-${randomUUID().slice(0, 12)}@example.com`;

/** Full addresses, because pages inside the desktop app have no base URL. */
export const at = (page: Page, path: string) => (page.url().startsWith("http") ? new URL(path, page.url()).href : path);

export async function register(page: Page, email = newEmail()): Promise<string> {
  await page.goto(at(page, "/register"));
  await page.getByLabel("Name (optional)").fill("Jordan Buyer");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Almost there" })).toBeVisible();
  await page.getByRole("link", { name: "Go to sign in" }).click();
  await signIn(page, email);
  return email;
}

export async function signIn(page: Page, email: string) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

/** Calls the API as the signed-in user of this page, with the CSRF header a real page would send. */
export async function call<T = unknown>(page: Page, method: string, path: string, data?: unknown): Promise<{ status: number; body: T }> {
  const req: APIRequestContext = page.request;
  const me = (await (await req.get(at(page, "/api/auth/me"))).json()) as { csrf_token: string };
  const res = await req.fetch(at(page, `/api${path}`), { method, data, headers: { "X-CSRF-Token": me.csrf_token, Origin: new URL(page.url()).origin } });
  return { status: res.status(), body: (await res.json().catch(() => null)) as T };
}
