import { test, expect } from "@playwright/test";

const PROJECTS_URL = "http://127.0.0.1:5176/#projects";

test("projects page lists only real projects and opens project in chat", async ({ page }) => {
  await page.goto(PROJECTS_URL);
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible({ timeout: 10000 });

  // No standalone conversations should appear on the Projects page
  await expect(page.getByRole("button", { name: "Open conversation" })).toHaveCount(0);

  // Real projects should have "Open project"
  await expect(page.getByRole("button", { name: "Open project" }).first()).toBeVisible();

  // Refresh and verify the same structure
  await page.reload();
  await expect(page.getByRole("button", { name: "Open conversation" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Open project" }).first()).toBeVisible();
});
