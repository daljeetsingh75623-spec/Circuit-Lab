import { test, expect } from "@playwright/test";

test("local project retains chat and blocks offline approval", async ({
  page,
}) => {
  await page.route("**/api/projects", (route) => route.abort());
  await page.goto("/chat.html");
  await expect(page.getByText(/Local demo · Chats/)).toBeVisible();
  await expect(page.locator("nav button")).toHaveCount(6);
  await expect(page.getByText(/workflow stages|stage 1/i)).toHaveCount(0);
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("New project");
  await page.getByLabel("Project name").fill("Amplifier");
  await click("Create project");
  const input = page.getByLabel("Engineering prompt");
  await input.fill(
    "Design an op-amp with a 1.8 V supply. IC01-01 settling test.",
  );
  await input.press("Enter");
  await expect(page.getByText(/Please specify/)).toBeVisible();
  await click("New chat");
  await expect(page.getByText(/Please specify/)).toHaveCount(0);
  await click("Amplifier");
  await page.reload();
  await expect(page.getByText(/Please specify/)).toBeVisible();
  await input.fill("load 4 pF, power 2 mW, check PVT corners");
  await click("Send");
  await expect(page.getByText("Check draft with backend")).toBeVisible();
  await expect(page.locator(".eaBest h3")).toContainText(
    "Miller-compensated CMOS op-amp",
  );
  await expect(page.locator(".eaBest")).toContainText(
    "Your prompt references IC01",
  );
  await page.reload();
  await expect(page.locator(".eaBest h3")).toContainText("IC01");
  await page.getByText("View circuit details").click();
  await expect(page.getByRole("table")).toBeVisible();
  await click("Design Studio");
  await expect(page.getByRole("alert")).toContainText("architecture approval");
  await expect(page).toHaveURL(/chat.html/);
});

test("mobile navigation and existing project approval", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 720 });
  const requirements = {
    circuit_type: "Differential CTLE",
    raw_prompt: "Differential CTLE",
    missing_parameters: [],
    pdk_name: "gpdk045",
    pdk_validation: { metadata_source: "user_supplied" },
  };
  const review = {
    req: requirements,
    complete: true,
    compatible: true,
    ip: { matches: [] },
    arch: null,
    ready: false,
  };
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("requirements/approve")) requirements.approved = true;
    if (path.endsWith("architecture/generate"))
      review.arch = {
        recommended_topology: "Test topology",
        blocks: [{ id: "input", name: "Input stage", role: "Amplification" }],
      };
    if (path.endsWith("architecture/approve")) {
      review.arch.approved = true;
      review.ready = true;
    }
    const responses = {
      "/api/designs/d/chat-review": review,
      "/api/designs/d/architecture/generate": { architecture: review.arch },
      "/api/designs/d/architecture/approve": { architecture: review.arch },
      "/api/projects": [{ id: "p", name: "Receiver" }],
      "/api/projects/p/designs": [{ id: "d" }],
      "/api/designs/d/requirements": { requirements },
      "/api/designs/d/requirements/approve": {
        requirements: { ...requirements, approved: true },
      },
    };
    return route.fulfill({ json: responses[path] });
  });
  await page.goto("/chat.html");
  for (const button of await page.locator("nav button").all())
    await expect(button).toBeInViewport({ ratio: 1 });
  await page.getByLabel("Show sidebar").click();
  await page.getByText("Existing projects").click();
  await page.getByText("Receiver").click();
  await expect(page.getByText(/No matching circuits/)).toBeVisible();
  await page
    .getByText("Confirm requirements and generate architecture")
    .click();
  await expect(page.getByText("Test topology")).toBeVisible();
  await expect(page).toHaveURL(/chat.html/);
  await page.getByText("Approve architecture and open Design Studio").click();
  await expect(page.locator("h1")).toHaveText("Differential CTLE");
});

test("SKY130 lookup shows proposed criteria separately from Level 1 results", async ({
  page,
}) => {
  await page.route("**/api/projects", (route) => route.abort());
  await page.goto("/chat.html");
  await page
    .getByLabel("Engineering prompt")
    .fill("SKY130A differential CTLE IC02");
  await page.getByLabel("Send").click();
  await page.getByText("View circuit details").click();
  await expect(page.getByText(/SKY130A candidate/)).toBeVisible();
  await expect(
    page.getByRole("table", { name: "SKY130 test criteria" }),
  ).toContainText("100 to 600 MHz");
  await page.getByText("Device mappings and stimulus").click();
  await expect(page.getByText(/XM1 on ip sp/)).toBeVisible();
  await page.getByText("Model voltage ranges").click();
  await expect(page.getByText(/VBS -0.1 to 1.95 V/)).toBeVisible();
  await expect(page.getByText(/Level 1 SPICE netlist/)).toHaveCount(0);
});
