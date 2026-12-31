import { expect, test } from "@playwright/test";
import { register } from "../support/helpers.ts";

/** The whole purchase, in the order of the product directive. Dealer replies come from the built-in simulator. */
test("a buyer researches, negotiates and audits a purchase", async ({ page }) => {
  await test.step("1. register", () => register(page));

  await test.step("2 and 3. search and find a vehicle", async () => {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Find a vehicle" }).click();
    await page.getByLabel("Make", { exact: true }).fill("Honda");
    await page.getByLabel("ZIP code").fill("60601");
    await page.getByLabel("Within").selectOption("500");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    const results = page.getByRole("region", { name: /\d+ vehicles?/ });
    await expect(results.getByText("Demo").first()).toBeVisible();
    await page.getByRole("button", { name: "Save this search" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Save search" }).click();
    await expect(page.getByRole("region", { name: "Saved searches" }).getByRole("listitem")).toHaveCount(1);
    await results.getByRole("link").first().click();
    await expect(page).toHaveURL(/\/vehicles\//);
  });

  await test.step("4. analyze the price", async () => {
    await page.getByRole("link", { name: "Work out the full price" }).click();
    await page.getByLabel("State").selectOption("IL");
    await page.getByLabel("Documentation fee").fill("367");
    await page.getByRole("button", { name: "Add a charge" }).click();
    await page.getByRole("textbox", { name: "Charge 1" }).fill("Nitrogen tires");
    await page.getByLabel("Amount").fill("299");
    await page.getByRole("button", { name: "Calculate and check" }).click();
    await expect(page.getByRole("table", { name: /price/i }).first()).toContainText("Nitrogen tires");
    await page.goBack();
    await expect(page.getByRole("link", { name: "Negotiate", exact: true })).toBeVisible();
  });

  await test.step("5 and 6. choose dealerships and create a negotiation", async () => {
    await page.getByRole("link", { name: "Negotiate", exact: true }).click();
    await expect(page.getByLabel("Target out-the-door price")).toHaveValue(/\d/);
    const dealers = page.getByRole("region", { name: "Dealerships to contact" }).getByRole("checkbox");
    await dealers.nth(0).check();
    await dealers.nth(1).check();
    await page.getByRole("button", { name: "Create negotiation" }).click();
    await expect(page).toHaveURL(/\/negotiations\/[0-9a-f-]{36}/);
    await page.getByRole("button", { name: "Start negotiation" }).click();
  });

  const panel = page.getByRole("tabpanel");
  await test.step("7. approve the request and receive a simulated reply", async () => {
    await expect(panel.getByText("Needs your approval")).toBeVisible();
    await panel.getByRole("button", { name: "Approve and send" }).click();
    await expect(panel.getByRole("listitem").filter({ hasText: "Received" }).getByText("Simulated", { exact: true })).toBeVisible({ timeout: 40_000 });
  });

  await test.step("8. generate and send a counteroffer", async () => {
    // The first follow-up may question fees. Keep approving until a counteroffer goes out.
    for (let i = 0; i < 4 && !(await panel.getByText(/^Offers \$/).count()); i++) {
      await panel.getByRole("button", { name: "Approve and send" }).click({ timeout: 40_000 });
      await page.waitForTimeout(1500);
    }
    await expect(panel.getByText(/^Offers \$/).first()).toBeVisible();
  });
  const negotiation = page.url();
  const id = negotiation.split("/").pop()!;

  await test.step("9 and 10. upload an agreement and see the discrepancies", async () => {
    await page.getByRole("link", { name: "Check a document" }).click();
    await expect(page.getByLabel("Compare with a negotiation")).toHaveValue(id);
    await page.getByLabel("File").setInputFiles({ name: "purchase-agreement.txt", mimeType: "text/plain", buffer: Buffer.from("RETAIL PURCHASE AGREEMENT\nVehicle price: $58,000.00\nDocumentation fee: $367.00\nPaint protection package: $1,495.00\nVIN etching: $299.00\nSales tax: $4,200.00\nTotal out-the-door price: $64,361.00\n") });
    await page.getByRole("button", { name: "Upload and check" }).click();
    const compared = page.getByRole("region", { name: "Compared with your negotiated offer" });
    await expect(compared).toContainText("more than agreed", { timeout: 40_000 });
    await expect(compared).toContainText("Paint protection package");
  });

  await test.step("11. create the final report", async () => {
    await page.goto(negotiation);
    await page.getByRole("tab", { name: /Record/ }).click();
    await expect(page.getByText("The record is complete")).toBeVisible();
    await page.getByRole("tab", { name: /Results/ }).click();
    await page.getByRole("button", { name: "Create a report" }).click();
    await expect(page).toHaveURL(/\/reports\//);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("report");
    await expect(page.getByRole("heading", { name: "purchase-agreement.txt" })).toBeVisible();
    await expect(page.getByText("Simulated").first()).toBeVisible();
  });
});
