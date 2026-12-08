import { expect, test, type Page } from "@playwright/test";

async function openMap(page: Page) {
  await page.goto("/dashboard/");
  await page.getByRole("button", { name: "Run scan" }).click();
  await page.getByRole("button", { name: "Dependency map" }).click();
  await expect(
    page.getByRole("heading", { name: "Dependency map" }),
  ).toBeVisible();
}

test("real report opens an interactive graph with evidence and filters", async ({
  page,
}) => {
  await openMap(page);
  const graph = page.getByLabel("Dependency graph canvas");
  const flask = graph.getByLabel(/Flask, Backend,/);
  await flask.click();
  const detail = page.getByLabel("Component details");
  await expect(detail.getByRole("heading", { name: "Flask" })).toBeVisible();
  await expect(
    detail.getByText("Direct declaration of flask.").first(),
  ).toBeVisible();
  await expect(
    detail.getByText("Likely uses · inferred").first(),
  ).toBeVisible();
  await expect(
    graph.locator('[aria-label="Depends on, verified"]').first(),
  ).toBeAttached();

  const viewport = graph.locator(".react-flow__viewport");
  const initial = await viewport.getAttribute("style");
  await graph.getByRole("button", { name: /zoom in/i }).click();
  await expect(viewport).not.toHaveAttribute("style", initial ?? "");
  const zoomed = await viewport.getAttribute("style");
  const box = await graph.boundingBox();
  if (!box) throw new Error("Map canvas is missing");
  await page.mouse.move(box.x + 12, box.y + 12);
  await page.mouse.down();
  await page.mouse.move(box.x + 80, box.y + 40, { steps: 6 });
  await page.mouse.up();
  await expect(viewport).not.toHaveAttribute("style", zoomed ?? "");

  await page.getByLabel("Component type").selectOption("database");
  await expect(graph.getByLabel("db, Database, Unknown")).toBeVisible();
  await expect(flask).toHaveCount(0);
  await page.getByLabel("Inspect component").selectOption("service:db");
  await expect(detail.getByText("Depends on · verified")).toBeVisible();
  await page.getByLabel("Search components").fill("missing component");
  await expect(
    page.getByText("No components match these filters."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Reset filters" }).click();
  await expect(flask).toBeVisible();
  await page.getByLabel("Relationship").selectOption("inferred");
  await expect(
    graph.locator('[aria-label="Depends on, verified"]'),
  ).toHaveCount(0);
  await expect(
    graph.locator('[aria-label="Likely uses, inferred"]').first(),
  ).toBeAttached();
});

test("map and details fit a narrow viewport", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openMap(page);
  await page.getByLabel("Inspect component").selectOption("service:cache");
  await expect(
    page
      .getByLabel("Component details")
      .getByRole("heading", { name: "cache" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});

test("an older scan report shows a map-specific recovery message", async ({
  page,
}) => {
  await page.route("**/api/scan", (route) =>
    route.fulfill({
      json: {
        root: "/fixture",
        projects: [],
        files_checked: 0,
        findings: [],
        checks: [],
      },
    }),
  );
  await openMap(page);
  await expect(page.getByText(/scan has no map data/i)).toBeVisible();
  await expect(page.getByLabel("Dependency graph canvas")).toHaveCount(0);
});
