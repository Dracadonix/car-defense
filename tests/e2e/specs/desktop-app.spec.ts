import { _electron, expect, test, type ElectronApplication, type Page } from "@playwright/test";
import { mkdtempSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { populate } from "../support/fixture.ts";
import { register } from "../support/helpers.ts";

declare global {
  interface Window { dealerdefense?: Record<string, unknown> }
}

const root = fileURLToPath(new URL("../../../apps/desktop", import.meta.url));
const electron = createRequire(join(root, "package.json"))("electron") as unknown as string;

const pageAt = async (app: ElectronApplication, match: RegExp): Promise<Page> => {
  await expect.poll(() => app.windows().some((w) => match.test(w.url())), { timeout: 20_000 }).toBe(true);
  return app.windows().find((w) => match.test(w.url()))!;
};

test("the desktop app connects, signs in, notifies and stays on its server", async ({ baseURL }) => {
  const data = mkdtempSync(join(tmpdir(), "dd-desktop-"));
  const env = { ...process.env, DD_USER_DATA: data, DD_POLL_MS: "700" } as Record<string, string>;
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await _electron.launch({ executablePath: electron, args: [root, "--no-sandbox", "--password-store=basic"], env });
  await app.evaluate(({ app: a, shell }) => {
    const g = globalThis as unknown as { notes: string[]; opened: string[] };
    g.notes = [];
    g.opened = [];
    (a as unknown as { on(n: string, f: (t: string) => void): void }).on("dd-notified", (t) => g.notes.push(t));
    shell.openExternal = async (u) => { g.opened.push(u); };
  });

  const setup = await pageAt(app, /^app:\/\/setup/);
  await expect(setup.getByRole("heading", { name: "Connect to DealerDefense" })).toBeVisible();
  if (process.env.SHOTS) await setup.screenshot({ path: `${process.env.SHOTS}/app-setup.png` });
  await setup.getByLabel("Address").fill("http://dealerdefense.example.com");
  await setup.getByRole("button", { name: "Connect" }).click();
  await expect(setup.getByText("must start with https://")).toBeVisible();
  await setup.getByLabel("Address").fill(baseURL!);
  await setup.getByRole("button", { name: "Connect" }).click();

  const page = await pageAt(app, /\/login/);
  expect(await page.evaluate(() => ({ node: typeof (window as unknown as { require?: unknown }).require, setup: "setup" in window, bridge: Object.keys(window.dealerdefense ?? {}).sort() }))).toEqual({ node: "undefined", setup: false, bridge: ["openSettings", "platform", "version"] });
  await page.goto(`${baseURL}/register`);
  await register(page);
  await page.waitForTimeout(2000); // Lets one poll set the starting point.
  await populate(page);
  await expect.poll(() => app.evaluate(() => (globalThis as unknown as { notes: string[] }).notes.join("|")), { timeout: 20_000 }).toMatch(/replied|Review a message/);

  await page.evaluate(() => { window.location.href = "https://evil.example/"; });
  await expect.poll(() => app.evaluate(() => (globalThis as unknown as { opened: string[] }).opened)).toEqual(["https://evil.example/"]);
  expect(new URL(page.url()).origin).toBe(baseURL);

  await page.goto(`${baseURL}/settings`);
  await page.getByRole("button", { name: "Desktop app settings" }).click();
  const settings = await pageAt(app, /^app:\/\/setup/);
  await expect(settings.getByRole("heading", { name: "Desktop settings" })).toBeVisible();
  await app.close();
  const saved = readFileSync(join(data, "settings.json"), "utf8");
  expect(JSON.parse(saved)).toMatchObject({ server: baseURL, notifications: true });
});
