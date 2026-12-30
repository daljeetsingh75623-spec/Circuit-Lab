import { test, expect } from "@playwright/test";

test("local project retains chat and blocks offline approval", async ({
  page,
}) => {
  await page.route("**/api/projects", (route) => route.abort());
  await page.goto("/chat.html");
  await expect(
    page.getByText(/Workflow execution and PDK verification unavailable/),
  ).toBeVisible();
  await expect(page.locator("nav button")).toHaveCount(6);
  await expect(page.getByText(/workflow stages|stage 1/i)).toHaveCount(0);
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("Start Local Demo");
  const input = page.getByLabel("Engineering prompt");
  await input.fill(
    "Design an op-amp with a 1.8 V supply. IC01-01 settling test.",
  );
  await input.press("Enter");
  await expect(page.getByText(/Please specify/)).toBeVisible();
  await click("New chat");
  await expect(page.getByText(/Please specify/)).toHaveCount(0);
  await click("Local Demo");
  await page.reload();
  await expect(page.getByText(/Please specify/)).toBeVisible();
  await input.fill("load 4 pF, power 2 mW, check PVT corners");
  await click("Send");
  await expect(
    page.getByText("Local Demo · Browser only · Unverified"),
  ).toBeVisible();
  await expect(page.locator(".eaBest h3").last()).toContainText(
    "Miller-compensated CMOS op-amp",
  );
  await expect(page.locator(".eaBest").last()).toContainText(
    "Your prompt references IC01",
  );
  await page.reload();
  await expect(page.locator(".eaBest h3").last()).toContainText("IC01");
  await page.getByText("View circuit details").last().click();
  await expect(page.getByRole("table")).toBeVisible();
  await click("Design Studio");
  await expect(page.getByRole("alert")).toContainText("architecture approval");
  await expect(page).toHaveURL(/chat.html/);
});

test("mobile navigation and existing project approval", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 720 });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  await page.goto("/chat.html");
  for (const button of await page.locator("nav button").all())
    await expect(button).toBeInViewport({ ratio: 1 });
  await page.getByLabel("Show sidebar").click();
  await page.getByText("New project").click();
  await page.getByLabel("Project name").fill("Receiver");
  await page.getByText("Create project").click();
  await expect(page.locator(".eaTitle")).toContainText("Receiver");
  const input = page.getByLabel("Engineering prompt");
  await input.fill("Differential CTLE 1.8 V in gpdk045");
  await input.press("Enter");
  await expect(page.getByText(/gpdk045 is unsupported/).first()).toBeVisible();
  await page.getByText("Continue with Generic Simulation").click();
  await expect(page.getByText("Approve & Open Design Studio")).toBeVisible();
  await page.reload();
  await expect(page.locator(".eaBest h3")).toHaveCount(2);
  await page.getByLabel("Show sidebar").click();
  await page.getByText("Existing projects").click();
  await page.getByRole("dialog").getByText("Receiver").click();
  await page.getByText("Approve & Open Design Studio").click();
  await expect(page.locator("h1")).toHaveText("Differential CTLE");
  await expect(page.locator(".netGrid svg")).toHaveCount(15);
  await page.getByText("View Proposed Netlist").click();
  await expect(page.locator("pre:visible").first()).toContainText(
    "M1 on ip sp 0 N",
  );
  await page.getByText("Back to chat").click();
  await expect(page.locator(".eaMessage.user")).toHaveCount(3);
  expect(errors).toEqual([]);
});

test("refresh, interrupted connection and backend recovery", async ({
  page,
  request,
}) => {
  test.setTimeout(70000);
  const diag = await (
    await request.get("http://127.0.0.1:18017/api/diagnostics")
  ).json();
  test.skip(
    !diag.pdk_available || !diag.ngspice_available,
    "requires installed model files and simulator",
  );
  await page.goto("/chat.html");
  const input = page.getByLabel("Engineering prompt");
  await input.fill("Design a five-stage CMOS ring oscillator using IC04.");
  await input.press("Enter");
  await expect(page.locator(".eaBest")).toHaveCount(1);
  await input.fill("Use SKY130A.");
  await input.press("Enter");
  await expect(page.locator(".flowTracker")).toContainText("Elaborating", {
    timeout: 12000,
  });
  await page.reload();
  await expect(page.locator(".eaBest")).toHaveCount(2);
  await page.route("**/api/**", (route) => route.abort());
  await expect(
    page.getByText("Backend Disconnected", { exact: true }),
  ).toBeVisible({ timeout: 10000 });
  await expect(page.locator(".eaBest")).toHaveCount(2);
  await expect(page.getByRole("button", { name: "Send" })).toBeDisabled();
  await page.unroute("**/api/**");
  await expect(page.getByText("Approve & Open Design Studio")).toBeVisible({
    timeout: 40000,
  });
  await page.evaluate(() => {
    localStorage.clear();
  });
  await page.reload();
  await expect(page.locator(".eaMessage.user")).toHaveCount(2);
  await expect(page.locator(".eaBest")).toHaveCount(2);
  await expect(page.locator(".flowTracker")).toContainText("4/4 complete");
});
