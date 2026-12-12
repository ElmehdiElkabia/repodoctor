import { expect, test } from "@playwright/test";

test("opens and refreshes a read-only repair plan from the local dashboard", async ({
  page,
}) => {
  await page.goto("/dashboard/");
  await page.getByRole("button", { name: "Run scan" }).click();
  await page.getByRole("button", { name: "Smart Repair", exact: true }).click();

  const panel = page.getByRole("region", { name: "Smart Repair" });
  const response = page.waitForResponse(
    (result) => new URL(result.url()).pathname === "/api/repairs",
  );
  await panel.getByRole("button", { name: "Load repair plan" }).click();
  expect((await response).ok()).toBe(true);
  await expect(
    panel.getByRole("list", { name: "Proposed repair actions" })
      .getByText(/Node\.js dependency react is missing/),
  ).toBeVisible();
  await expect(panel.getByRole("heading", { name: "Execution history" })).toBeVisible();
  await panel.getByRole("button", { name: "Refresh repairs" }).click();
  await expect(panel.getByRole("button", { name: "Refresh repairs" })).toBeEnabled();
});
