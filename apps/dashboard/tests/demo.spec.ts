import { expect, test } from "@playwright/test";

test("the demo shows every dashboard view from saved samples without the API", async ({ page }) => {
  const apiCalls: string[] = [];
  await page.route("**/api/**", (route) => {
    apiCalls.push(route.request().url());
    return route.abort();
  });
  await page.goto("/demo/");
  await expect(page.getByRole("heading", { level: 1, name: "Interactive demo" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Sample data" })).toBeVisible();
  await expect(page.getByText("examples/dependency-map", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Run scan|Rescan/ })).toHaveCount(0);

  await expect(page.getByRole("button", { name: "Full-stack service" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Docker availability", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Dependency map" }).click();
  await expect(page.locator(".react-flow__node").first()).toBeVisible();

  await page.getByRole("button", { name: "Root Cause Explorer" }).click();
  await expect(page.getByRole("heading", { name: "Root Cause Explorer" })).toBeVisible();

  await page.getByRole("button", { name: "Smart Repair" }).click();
  await expect(page.getByRole("button", { name: /Load repair plan|Refresh repairs/ })).toHaveCount(0);
  await expect(page.getByText("No repair executions recorded.")).toBeVisible();

  await page.getByRole("button", { name: "Health card", exact: true }).click();
  await expect(page.getByRole("button", { name: /Create health card|Refresh card/ })).toHaveCount(0);
  await expect(page.getByText(/^Setup health: \d+ errors?$/)).toBeVisible();

  await page.getByRole("button", { name: "Python onboarding" }).click();
  await expect(page.getByRole("status").filter({ hasText: /^Showing Python onboarding: 3 errors and 0 warnings\.$/ })).toBeAttached();
  await expect(page.getByText("examples/python-onboarding", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Diagnostic results" })).toHaveAttribute("aria-pressed", "true");

  await page.getByRole("button", { name: "Onboarding", exact: true }).click();
  await expect(page.getByText("REPODOCTOR_DEMO_DATABASE_URL").first()).toBeVisible();

  const row = page.getByRole("row", { name: /REPODOCTOR_DEMO_DATABASE_URL/ });
  await expect(row.getByRole("cell", { name: "present", exact: true })).toBeVisible();
  await expect(row.getByRole("cell", { name: "missing", exact: true })).toBeVisible();

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export JSON" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.json$/);

  expect(apiCalls).toEqual([]);
});

test("the landing page and offline dashboard link to the demo", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Explore the demo" }).click();
  await expect(page).toHaveURL(/\/demo\/$/);
  await expect(page.getByRole("link", { name: "Demo" })).toHaveAttribute("aria-current", "page");
});
