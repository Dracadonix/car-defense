import { defineConfig, devices } from "@playwright/test";
import { fileURLToPath } from "node:url";

// Everything runs on its own ports with its own database, so a local development setup is left alone.
const root = fileURLToPath(new URL("../..", import.meta.url));
const API = 8100;
const WEB = 3100;
const db = process.env.E2E_DATABASE_URL ?? "postgresql://dealerdefense:dealerdefense@localhost:5432/dealerdefense_e2e";
const env = {
  DD_ENVIRONMENT: "test", DD_DATABASE_URL: db, DD_APP_URL: `http://localhost:${WEB}`, DD_DEMO_DATA: "true", DD_REQUIRE_EMAIL_VERIFICATION: "false",
  DD_NHTSA_ENABLED: "false", DD_AI_ENABLED: "false", DD_RATE_LIMIT_ENABLED: "false", DD_STORAGE_DIR: `${root}/tests/e2e/.storage`,
};
const python = process.env.E2E_PYTHON ?? ".venv/bin/python";

// Set E2E_BASE_URL to test a running demonstration stack instead, such as the Docker one.
const running = process.env.E2E_BASE_URL;

export default defineConfig({
  testDir: "specs",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: true,
  workers: 2,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: { baseURL: running ?? `http://localhost:${WEB}`, trace: "retain-on-failure" },
  projects: [
    { name: "app", testMatch: /desktop-app\.spec/ },
    { name: "desktop", testIgnore: /desktop-app\.spec/, use: { ...devices["Desktop Chrome"] } },
    { name: "phone", testMatch: /pages\.spec/, use: { ...devices["Pixel 7"] } },
  ],
  webServer: running ? undefined : [
    { name: "api", command: `${python} ../tests/e2e/support/prepare.py && exec ${python} -m uvicorn dealerdefense.api.app:app --port ${API}`, cwd: `${root}/backend`, env, url: `http://localhost:${API}/api/health/ready`, reuseExistingServer: false },
    { name: "worker", command: `sleep 4; exec ${python} -m dealerdefense.workers.main`, cwd: `${root}/backend`, env, wait: { stdout: /worker started/ }, reuseExistingServer: false },
    { name: "web", command: `npx next build && exec npx next start -p ${WEB}`, cwd: `${root}/apps/web`, env: { API_URL: `http://localhost:${API}` }, url: `http://localhost:${WEB}/login`, timeout: 180_000, reuseExistingServer: false },
  ],
});
