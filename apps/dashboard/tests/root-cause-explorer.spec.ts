import { createServer } from "node:net";

import { expect, test } from "@playwright/test";

test("ranks an observed port conflict and highlights its possible cascade", async ({
  page,
}) => {
  const listener = createServer();
  await new Promise<void>((resolve, reject) => {
    listener.once("error", (error: NodeJS.ErrnoException) => {
      if (error.code === "EADDRINUSE") resolve();
      else reject(error);
    });
    listener.listen(15432, "127.0.0.1", resolve);
  });
  try {
    await page.goto("/dashboard/");
    await page.getByRole("button", { name: "Run scan" }).click();
    await page.getByRole("button", { name: "Root Cause Explorer" }).click();

    const ranked = page.getByRole("list", { name: "Ranked hypotheses" });
    await ranked
      .getByRole("button", { name: /TCP port 15432 is occupied/ })
      .click();
    const details = page.getByRole("article", { name: "Hypothesis details" });
    await expect(
      details.getByText("Confirmed failure", { exact: true }),
    ).toBeVisible();
    await expect(
      details.getByRole("heading", { name: "Recommended next steps" }),
    ).toBeVisible();
    await details.locator("summary").filter({ hasText: /^web/ }).click();
    await expect(
      details.getByText("Host TCP 15432 → db → api → web"),
    ).toBeVisible();

    await details
      .getByRole("button", { name: "Show affected components" })
      .click();
    const canvas = page.getByLabel("Dependency graph canvas");
    await expect(
      canvas.getByLabel(/Host TCP 15432, Port, Failed, Hypothesis origin/),
    ).toBeVisible();
    await expect(
      canvas.getByLabel(/db, Database, Unknown, Potentially affected/),
    ).toBeVisible();
    await expect(
      canvas.getByLabel(/web, Service, Unknown, Potentially affected/),
    ).toBeVisible();
    await expect(
      canvas.getByLabel(/Depends on, verified, impact path/).first(),
    ).toBeAttached();
    await page.getByRole("button", { name: "Clear highlights" }).click();
    await expect(canvas.getByLabel(/Hypothesis origin/)).toHaveCount(0);
  } finally {
    if (listener.listening)
      await new Promise<void>((resolve) => listener.close(() => resolve()));
  }
});

test("older reports keep the diagnostic view and explain how to get analysis", async ({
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
  await page.goto("/dashboard/");
  await page.getByRole("button", { name: "Run scan" }).click();
  await page.getByRole("button", { name: "Root Cause Explorer" }).click();
  await expect(
    page.getByText(
      "Update the local RepoDoctor CLI and rescan to get root-cause analysis.",
    ),
  ).toBeVisible();
});
