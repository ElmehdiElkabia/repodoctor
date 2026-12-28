import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// Audit settled colors: transitions finish instantly with reduced motion.
test.use({ reducedMotion: "reduce" });

// WCAG 2.2 level A and AA rules, as checked by axe-core.
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa"];

async function violations(page: Page): Promise<string[]> {
  const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  return results.violations.flatMap((violation) =>
    violation.nodes.map(
      (node) => `${violation.id}: ${node.target.join(" ")} — ${node.failureSummary?.split("\n")[1]?.trim() ?? ""}`,
    ),
  );
}

async function expectAccessible(page: Page, view: string): Promise<void> {
  expect(await violations(page), view).toEqual([]);
}

for (const [path, heading] of [
  ["/", /blocking your setup/],
  ["/docs/", /Documentation|Docs/],
] as const) {
  test(`static page ${path} meets WCAG 2.2 AA`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toContainText(heading);
    await expectAccessible(page, path);
  });
}

test("every dashboard view meets WCAG 2.2 AA", async ({ page }) => {
  await page.goto("/dashboard/");
  await expectAccessible(page, "dashboard before a scan");
  await page.getByRole("button", { name: "Run scan" }).click();
  await expect(page.getByRole("button", { name: "Diagnostic results" })).toBeVisible();
  await expectAccessible(page, "diagnostic results");

  await page.getByRole("button", { name: "Dependency map" }).click();
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
  await expectAccessible(page, "dependency map");

  await page.getByRole("button", { name: "Root Cause Explorer" }).click();
  await expectAccessible(page, "root cause explorer");

  await page.getByRole("button", { name: "Smart Repair" }).click();
  await page.getByRole("button", { name: "Load repair plan" }).click();
  await expect(page.getByRole("button", { name: "Refresh repairs" })).toBeVisible();
  await expectAccessible(page, "smart repair");

  await page.getByRole("button", { name: "Onboarding", exact: true }).click();
  await expectAccessible(page, "onboarding");

  await page.getByRole("button", { name: "Health card", exact: true }).click();
  await page.getByRole("button", { name: "Create health card" }).click();
  await expect(page.getByRole("button", { name: "Refresh card" })).toBeVisible();
  await expectAccessible(page, "health card");
});

test("the public demo meets WCAG 2.2 AA in every view", async ({ page }) => {
  await page.goto("/demo/");
  await expect(page.getByRole("heading", { name: "Sample data" })).toBeVisible();
  await expectAccessible(page, "demo results");
  for (const view of ["Dependency map", "Root Cause Explorer", "Smart Repair", "Onboarding", "Health card"]) {
    await page.getByRole("button", { name: view, exact: true }).click();
    if (view === "Dependency map") await expect(page.locator(".react-flow__node").first()).toBeVisible();
    await expectAccessible(page, `demo ${view}`);
  }
  await page.getByRole("button", { name: "Node.js onboarding" }).click();
  await expectAccessible(page, "demo second sample");
});

test("history and comparison pages meet WCAG 2.2 AA", async ({ page }) => {
  const checkpoint = (id: number, health: string) => ({
    id, captured_at: `2025-03-0${id}T12:00:00Z`, last_seen_at: `2025-03-0${id}T12:00:00Z`,
    git_commit: "a".repeat(40), captures: 1, health,
  });
  await page.route("**/api/history", (route) => route.fulfill({
    json: {
      retention: 100,
      next_before: null,
      entries: [
        { checkpoint: checkpoint(2, "failed"), regression: true, previous_health: "healthy", drift: ["Configuration"] },
        { checkpoint: checkpoint(1, "healthy"), regression: false, previous_health: null, drift: [] },
      ],
    },
  }));
  await page.route("**/api/history/compare?*", (route) => route.fulfill({
    json: {
      baseline: checkpoint(1, "healthy"), candidate: checkpoint(2, "failed"), regression: true,
      transition: { rows: [{
        name: "DATABASE_URL", category: "Environment variable", baseline: "present",
        candidate: "missing", relevance: "impact", explanation: "Required name is missing.",
        action: "Check the environment setup.",
      }] },
    },
  }));
  await page.goto("/dashboard/history/");
  await expect(page.getByRole("button", { name: "Use checkpoint #1 as baseline" })).toBeVisible();
  await expectAccessible(page, "history");
  await page.getByRole("button", { name: "Use checkpoint #1 as baseline" }).click();
  await page.getByRole("button", { name: "Compare checkpoints" }).click();
  await expect(page.getByRole("row", { name: /DATABASE_URL/ })).toBeVisible();
  await expectAccessible(page, "history comparison");

  const snapshot = {
    schema_version: 1, platform: { os: "linux", architecture: "x86_64" }, runtimes: {},
    dependencies: {}, services: {}, ports: {}, environment: { DATABASE_URL: "present" },
  };
  await page.goto("/dashboard/compare/");
  await expectAccessible(page, "comparison");
  for (const [label, environment] of [
    ["Baseline snapshot", { DATABASE_URL: "present" }],
    ["Candidate snapshot", { DATABASE_URL: "missing" }],
  ] as const) {
    await page.getByLabel(label).setInputFiles({
      name: "snapshot.json", mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify({ ...snapshot, environment })),
    });
  }
  await page.getByRole("button", { name: "Compare snapshots" }).click();
  await expect(page.getByRole("row", { name: /DATABASE_URL/ })).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: /^Comparison ready: 1 difference/ })).toBeAttached();
  await expectAccessible(page, "comparison results");
});

test("announces results and supports keyboard-only map inspection", async ({ page }) => {
  await page.goto("/dashboard/");
  const status = page.getByRole("status").filter({ hasText: /^Scan complete/ });
  await page.getByRole("button", { name: "Run scan" }).click();
  await expect(status).toHaveText(/^Scan complete: \d+ errors? and \d+ warnings?\.$/);

  await page.getByRole("button", { name: "Dependency map" }).click();
  const node = page.locator(".react-flow__node").first();
  await expect(node).toBeVisible();
  await expect(page.getByRole("group", { name: "Dependency graph canvas" })).toHaveAccessibleDescription(
    /Enter to inspect/,
  );
  await node.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("combobox", { name: "Inspect component" })).not.toHaveValue("");
  await expect(page.getByRole("complementary", { name: "Component details" }).getByRole("heading", { level: 3 })).toBeVisible();

  await page.getByRole("button", { name: "Health card", exact: true }).click();
  await page.getByRole("button", { name: "Create health card" }).click();
  await expect(page.getByRole("status").filter({ hasText: /^Health card ready/ })).toBeAttached();
});

test("honors reduced motion across components", async ({ page }) => {
  await page.goto("/dashboard/");
  const duration = await page
    .getByRole("button", { name: "Run scan" })
    .evaluate((element) => getComputedStyle(element).transitionDuration);
  expect(parseFloat(duration)).toBeLessThan(0.001);
});

test("form field outlines have 3:1 contrast with their surroundings", async ({ page }) => {
  await page.goto("/dashboard/");
  await page.getByRole("button", { name: "Run scan" }).click();
  await page.getByRole("button", { name: "Dependency map" }).click();
  const fields = page.locator("main select, main input[type=search], main input[type=text]");
  await expect(fields.first()).toBeVisible();
  const ratios = await fields.evaluateAll((elements) => {
    const channel = (value: number) => {
      const c = value / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    };
    const luminance = (color: string) => {
      const [r, g, b] = (color.match(/\d+(\.\d+)?/g) ?? []).map(Number);
      return 0.2126 * channel(r!) + 0.7152 * channel(g!) + 0.0722 * channel(b!);
    };
    const backdrop = (element: Element | null): string => {
      while (element) {
        const color = getComputedStyle(element).backgroundColor;
        if (!/rgba\(.*,\s*0\)$/.test(color) && color !== "transparent") return color;
        element = element.parentElement;
      }
      return "rgb(11, 12, 13)";
    };
    return elements.map((element) => {
      const border = luminance(getComputedStyle(element).borderTopColor);
      const around = luminance(backdrop(element.parentElement));
      return (Math.max(border, around) + 0.05) / (Math.min(border, around) + 0.05);
    });
  });
  expect(ratios.length).toBeGreaterThan(0);
  for (const ratio of ratios) expect(ratio).toBeGreaterThanOrEqual(3);
});
