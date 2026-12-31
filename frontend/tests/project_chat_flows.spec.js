import { test, expect } from "@playwright/test";

const BASE_URL = "http://127.0.0.1:5176/chat.html";

test("project and chat organisation flows", async ({ page }) => {
  await page.goto(BASE_URL);
  await expect(page.getByText("Backend Connected")).toBeVisible({ timeout: 10000 });

  // Open sidebar if collapsed
  const sidebar = page.locator("aside.eaSidebar");
  if (!(await sidebar.isVisible())) {
    await page.getByRole("button", { name: /open sidebar|show sidebar|menu/i }).click();
  }

  // 1. Create a project -> becomes active, opens empty chat with "New chat in PWTestProj"
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByPlaceholder("Project name").fill("PWTestProj");
  await page.getByRole("button", { name: "Create project" }).click();

  await expect(page.getByText("New chat in PWTestProj")).toBeVisible();

  // Send first message -> POST /api/conversations includes project_id
  const [convReq] = await Promise.all([
    page.waitForRequest((req) => req.url().includes("/api/conversations") && req.method() === "POST"),
    (async () => {
      await page.getByPlaceholder(/describe your circuit|engineering prompt/i).fill("Hello in PWTestProj");
      await page.getByRole("button", { name: "Send" }).click();
    })(),
  ]);
  const convBody = convReq.postDataJSON();
  expect(convBody.project_id).toBeTruthy();

  // Appears under PWTestProj immediately
  await expect(sidebar.getByText("Hello in PWTestProj")).toBeVisible({ timeout: 10000 });

  // 2. Clicking a project opens an empty chat labelled "New chat in PWTestProj"
  await sidebar.getByRole("button", { name: "PWTestProj", exact: true }).click();
  await expect(page.getByText("New chat in PWTestProj")).toBeVisible();

  // 3. Top "New chat" button clears active project
  await page.getByRole("button", { name: "New chat" }).click();
  await expect(page.getByText("New chat in PWTestProj")).toBeHidden();

  const [standaloneReq] = await Promise.all([
    page.waitForRequest((req) => req.url().includes("/api/conversations") && req.method() === "POST"),
    (async () => {
      await page.getByPlaceholder(/describe your circuit|engineering prompt/i).fill("Standalone PW chat");
      await page.getByRole("button", { name: "Send" }).click();
    })(),
  ]);
  expect(standaloneReq.postDataJSON().project_id).toBeNull();
  await expect(sidebar.getByText("Standalone PW chat")).toBeVisible({ timeout: 10000 });

  // 4. Opening an existing chat sets active project to that chat's project (or none)
  await sidebar.getByText("Hello in PWTestProj").click();
  // 5. Creating a project while another chat is open clears the open chat and sets new project active
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByPlaceholder("Project name").fill("PWTestProj2");
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page.getByText("New chat in PWTestProj2")).toBeVisible();

  // 6. Reload and verify persistence
  await page.reload();
  await expect(page.getByText("Backend Connected")).toBeVisible({ timeout: 10000 });
  if (!(await sidebar.isVisible())) {
    await page.getByRole("button", { name: /open sidebar|show sidebar|menu/i }).click();
  }
  await expect(sidebar.getByText("PWTestProj")).toBeVisible();
  await expect(sidebar.getByText("PWTestProj2")).toBeVisible();
  await expect(sidebar.getByText("Standalone PW chat")).toBeVisible();
});
