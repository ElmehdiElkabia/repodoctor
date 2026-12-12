import { expect, test } from "@playwright/test";

test("compares two files side by side using the local snapshot API", async ({ page }) => {
  const snapshot = {
    schema_version: 1,
    platform: { os: "linux", architecture: "x86_64" },
    runtimes: {},
    dependencies: {},
    services: {},
    ports: {},
    environment: { DATABASE_URL: "present" },
  };
  await page.goto("/dashboard/compare/");
  await page.getByLabel("Baseline snapshot").setInputFiles({
    name: "baseline.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(snapshot)),
  });
  await page.getByLabel("Candidate snapshot").setInputFiles({
    name: "candidate.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify({ ...snapshot, environment: { DATABASE_URL: "missing" } })),
  });
  await page.getByRole("button", { name: "Compare snapshots" }).click();
  const variable = page.getByRole("row", { name: /DATABASE_URL/ });
  await expect(variable.getByRole("cell", { name: "present", exact: true })).toBeVisible();
  await expect(variable.getByRole("cell", { name: "missing", exact: true })).toBeVisible();
  await expect(variable.getByText("Potential impact")).toBeVisible();
  await expect(page.getByRole("row", { name: /Architecture/ })).toHaveCount(0);
  await page.getByLabel("Show matching observations").check();
  await expect(page.getByRole("row", { name: /Architecture/ })).toBeVisible();
});
