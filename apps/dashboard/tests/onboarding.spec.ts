import { expect, test } from "@playwright/test";

test("shows an ordered setup checklist with commands and local blockers", async ({
  page,
}) => {
  await page.goto("/dashboard/");
  await page.getByRole("button", { name: "Run scan" }).click();
  await page.getByRole("button", { name: "Onboarding", exact: true }).click();

  const guide = page.getByRole("region", { name: "Onboarding guide" });
  await expect(guide.getByText(/need action on this machine/)).toBeVisible();
  const dependencies = guide.getByRole("list", { name: "Dependencies steps" });
  const node = dependencies.getByRole("listitem", {
    name: /Install Node\.js dependencies/,
  });
  await expect(node.getByText("Needs action")).toBeVisible();
  await expect(node.getByText(/No lockfile was found/)).toBeVisible();
  await expect(
    node.getByRole("list", { name: "Commands for Install Node.js dependencies" }),
  ).toContainText("npm install");
  await expect(node.getByText(/Node\.js dependency react is missing/)).toBeVisible();

  const steps = guide.getByRole("listitem", { name: /^Step \d+:/ });
  await expect(steps.first()).toHaveAccessibleName(/^Step 1: Install a compatible/);
  await expect(steps.last()).toHaveAccessibleName(/Verify the setup/);
});
