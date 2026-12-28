import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const labs = {
  enabled: ["lockfile-sync", "future-idea"],
  experiments: [
    {
      id: "lockfile-sync",
      title: "Lockfile sync",
      status: "failed",
      findings: [
        {
          severity: "error",
          code: "version-not-satisfied",
          message: "package-lock.json locks next at 14.0.0, outside its package.json dependencies range",
          path: "package.json",
          line: null,
          recommendation: "Run npm install in a trusted checkout and commit the updated lockfile.",
        },
      ],
      notes: ["1 declared dependency uses a dist-tag, alias, link, or non-registry source and was not compared."],
    },
  ],
  notices: ["Unknown experiment 'future-idea' was ignored."],
};

test.use({ reducedMotion: "reduce" });

test("shows Labs results apart from the stable results", async ({ page }) => {
  let failedChecks = -1;
  await page.route("**/api/scan", async (route) => {
    const response = await route.fetch();
    const report = await response.json();
    failedChecks = report.checks.filter((check: { status: string }) => check.status === "failed").length;
    await route.fulfill({ response, json: { ...report, labs } });
  });
  await page.goto("/dashboard/");
  await page.getByRole("button", { name: "Run scan" }).click();

  const panel = page.getByRole("region", { name: "Labs" });
  await expect(panel).toBeVisible();
  await expect(panel.getByText("not counted in the results above")).toBeVisible();
  await expect(panel.getByRole("heading", { name: /Lockfile sync/ })).toContainText("Failed");
  await expect(panel.getByText(/locks next at 14\.0\.0/)).toBeVisible();
  await expect(panel.getByText(/was not compared/)).toBeVisible();
  await expect(panel.getByText("Unknown experiment 'future-idea' was ignored.")).toBeVisible();

  // Experimental results never change the stable summary.
  await expect(page.getByRole("definition").nth(1)).toHaveText(String(failedChecks));

  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa"])
    .analyze();
  expect(results.violations.map((violation) => violation.id)).toEqual([]);

  await page.getByRole("button", { name: "Failed", exact: true }).click();
  await expect(panel).toBeVisible();
});

test("reports without Labs show no panel", async ({ page }) => {
  await page.goto("/dashboard/");
  await page.getByRole("button", { name: "Run scan" }).click();
  await expect(page.getByRole("button", { name: "Diagnostic results" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Labs" })).toHaveCount(0);
});
