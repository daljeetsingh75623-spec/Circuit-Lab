import { test, expect } from "@playwright/test";

import { ctleExample } from "../src/design";

test("Phase 8.2: Six-agent workflow end-to-end journey", async ({ page }) => {
  await page.addInitScript((brief) => { sessionStorage.viraBrief = brief; }, ctleExample);
  await page.goto("/requirements.html");
  await expect(page).toHaveURL(/requirements\.html/);

  // 1. Analyze requirements to create disposable backend design
  await page.locator("#analyzeRequirements").click();
  await expect(page.getByLabel("Extracted requirements")).toBeVisible({ timeout: 10000 });

  // 2. Verify Six-Agent Workflow Dashboard & all 6 agents appear
  const dash = page.getByLabel("Six-agent workflow dashboard");
  await expect(dash).toBeVisible();
  await expect(dash).toContainText("1. Requirements Analysis Agent");
  await expect(dash).toContainText("2. Circuit Architecture Agent");
  await expect(dash).toContainText("3. Schematic Generation Agent");
  await expect(dash).toContainText("4. Device Sizing & Optimization Agent");
  await expect(dash).toContainText("5. Simulation Agent");
  await expect(dash).toContainText("6. Verification & Physical Design Agent");

  // 3. Start workflow
  await dash.getByRole("button", { name: "Start / Restart Workflow" }).click();
  await expect(dash).toContainText("State: requirements_review", { timeout: 10000 });

  // 4. Approve requirements
  await dash.getByRole("button", { name: "Approve", exact: true }).first().click();
  await expect(dash).toContainText("State: requirements_approved", { timeout: 10000 });

  // 5. Advance to Architecture -> Reject with reason -> Approve
  await dash.getByRole("button", { name: "Advance / Resume Next Stage" }).click();
  await expect(dash).toContainText("State: architecture_review", { timeout: 10000 });

  await dash.getByPlaceholder("Reason for rejecting a stage...").fill("Check CMFB");
  await dash.getByRole("button", { name: "Reject", exact: true }).first().click();
  await expect(dash).toContainText("Error: Check CMFB", { timeout: 10000 });

  await dash.getByRole("button", { name: "Approve", exact: true }).first().click();
  await expect(dash).toContainText("State: architecture_approved", { timeout: 10000 });

  // 6. Advance to Schematic -> Approve
  await dash.getByRole("button", { name: "Advance / Resume Next Stage" }).click();
  await expect(dash).toContainText("State: schematic_review", { timeout: 10000 });
  await dash.getByRole("button", { name: "Approve", exact: true }).first().click();
  await expect(dash).toContainText("State: schematic_approved", { timeout: 10000 });

  // 7. Advance to Sizing -> Approve
  await dash.getByRole("button", { name: "Advance / Resume Next Stage" }).click();
  await expect(dash).toContainText("State: sizing_review", { timeout: 10000 });
  await dash.getByRole("button", { name: "Approve", exact: true }).first().click();
  await expect(dash).toContainText("State: sizing_approved", { timeout: 10000 });

  // 8. Advance to Simulation (blocked without ngspice) & Verification (blocked)
  await dash.getByRole("button", { name: "Advance / Resume Next Stage" }).click();
  await expect(dash).toContainText("[blocked]", { timeout: 10000 });
  await dash.getByRole("button", { name: "Advance / Resume Next Stage" }).click();
  await expect(dash).toContainText("State: verification_review", { timeout: 10000 });

  // 9. Inspect Artifact & Workflow History
  await dash.getByRole("button", { name: "Inspect Artifact" }).first().click();
  await expect(dash.getByText("Artifact Viewer: requirements")).toBeVisible();
  await dash.getByText(/Workflow History/).click();
  await expect(dash).toContainText("approve");

  // 10. Reload browser and confirm workflow state persists
  await page.reload();
  await expect(dash).toContainText("State: verification_review", { timeout: 10000 });
});
