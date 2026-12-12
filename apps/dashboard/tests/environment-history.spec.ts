import { expect, test } from "@playwright/test";

test("shows a regression and compares two explicitly chosen checkpoints", async ({ page }) => {
  const items = [
    { id: 3, captured_at: "2025-03-02T12:00:00Z", health: "failed" },
    { id: 2, captured_at: "2025-03-01T12:00:00Z", health: "healthy" },
    { id: 1, captured_at: "2025-02-28T12:00:00Z", health: "healthy" },
  ].map((item) => ({
    ...item, last_seen_at: item.captured_at, git_commit: "a".repeat(40), captures: 1,
  }));
  await page.route("**/api/history", (route) => route.fulfill({
    json: {
      retention: 100,
      next_before: null,
      entries: items.map((checkpoint) => ({
        checkpoint, regression: checkpoint.id === 3,
        previous_health: checkpoint.id > 1 ? "healthy" : null,
        drift: checkpoint.id === 3 ? ["Configuration"] : [],
      })),
    },
  }));
  await page.route("**/api/history/compare?*", (route) => {
    const params = new URL(route.request().url()).searchParams;
    expect(params.get("baseline")).toBe("1");
    expect(params.get("candidate")).toBe("3");
    return route.fulfill({
      json: {
        baseline: items[2], candidate: items[0], regression: true,
        transition: { rows: [{
          name: "DATABASE_URL", category: "Environment variable", baseline: "present",
          candidate: "missing", relevance: "impact", explanation: "Required name is missing.",
          action: "Check the environment setup.",
        }] },
      },
    });
  });

  await page.goto("/dashboard/history/");
  await expect(page.getByText("Healthy → failed")).toBeVisible();
  await page.getByRole("button", { name: "Use checkpoint #1 as baseline" }).click();
  await page.getByRole("button", { name: "Compare checkpoints" }).click();
  const row = page.getByRole("row", { name: /DATABASE_URL/ });
  await expect(row.getByRole("cell", { name: "present", exact: true })).toBeVisible();
  await expect(row.getByRole("cell", { name: "missing", exact: true })).toBeVisible();
  await expect(page.getByText("Healthy → failed between selected checkpoints")).toBeVisible();
  await expect(page.getByText(/Timing alone does not establish the cause/)).toBeVisible();
});
