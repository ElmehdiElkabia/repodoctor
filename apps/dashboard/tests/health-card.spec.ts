import { expect, test } from "@playwright/test";

test("creates a shareable health card without project details", async ({
  page,
}) => {
  await page.goto("/dashboard/");
  await page.getByRole("button", { name: "Run scan" }).click();
  await page.getByRole("button", { name: "Health card", exact: true }).click();

  const panel = page.getByRole("region", { name: "Health card" });
  const response = page.waitForResponse(
    (result) => new URL(result.url()).pathname === "/api/health-card",
  );
  await panel.getByRole("button", { name: "Create health card" }).click();
  expect((await response).ok()).toBe(true);

  await expect(panel.getByText(/^Setup health: \d+ errors?$/)).toBeVisible();
  await expect(panel.getByRole("img", { name: /^Health card:/ })).toBeVisible();
  await expect(panel.getByRole("img", { name: /^Badge: setup/ })).toBeVisible();
  const markdown = panel.getByLabel("Health card Markdown", { exact: true });
  await expect(markdown).toContainText("| Node.js dependencies | Failed |");
  await expect(markdown).not.toContainText("react");
  await expect(markdown).not.toContainText("dependency-map");

  const download = page.waitForEvent("download");
  await panel.getByRole("button", { name: "Download badge SVG" }).click();
  expect((await download).suggestedFilename()).toBe("repodoctor-badge.svg");
  await panel.getByRole("button", { name: "Refresh card" }).click();
  await expect(panel.getByRole("button", { name: "Refresh card" })).toBeEnabled();
});
