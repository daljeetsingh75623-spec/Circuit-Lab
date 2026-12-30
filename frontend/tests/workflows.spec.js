import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
test.beforeEach(async ({ page }) => {
  page.setDefaultTimeout(4500);
  page.on("pageerror", (e) => {
    throw e;
  });
  page.on("console", (m) => {
    if (m.type() === "error") console.error(m.text());
  });
  await page.goto("/");
});
async function download(page, text) {
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    page.getByText(text, { exact: true }).click(),
  ]);
  return readFile(await file.path(), "utf8");
}
for (const ctle of [false, true])
  test(ctle ? "CTLE" : "op-amp", async ({ page }) => {
    const click = (text) => page.getByText(text, { exact: true }).click();
    await page.locator(".flowToggle").click();
    await page.locator("#themeSwitch").click();
    await click(ctle ? "Differential CTLE" : "Two-stage op-amp");
    await expect(page.locator("#message")).toHaveValue(
      ctle ? /gpdk045/ : /1.8 V/,
    );
    const brief = await page.locator("#message").inputValue();
    await page.locator("#message").press("Enter");
    await expect(page.locator(".eaThread")).toContainText(
      ctle ? "IC02" : "IC01",
    );
    // The standalone review editor reads its initial brief from session storage.
    await page.evaluate((value) => {
      sessionStorage.viraBrief = value;
    }, brief);
    await page.goto("/requirements.html");
    await expect(page.locator("#feedback")).toContainText(
      ctle ? "100 kHz" : "All component values and targets detected.",
    );
    await page.locator("#designText").fill("invalid");
    await expect(page.locator("#continueDesign")).toBeDisabled();
    await page.locator("#resetPrompt").click();
    await page.locator("#continueDesign").click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    if (ctle) {
      await expect(page.locator(".eqDiagram")).toBeVisible();
      await click("View test plan");
      await expect(page.getByText("ADE Maestro test plan")).toBeVisible();
      expect(
        JSON.parse(await download(page, "Export brief and test plan")).eq.cm,
      ).toBe("0.55");
    } else {
      await click("Architecture");
      await click("Approve two-stage design");
      await page.locator('[aria-label="Edit M1"]').press("Enter");
      await page.locator("#w").fill("32");
      await click("Save new revision");
      await click("Netlist");
      await expect(page.locator("pre")).toContainText("W=32u");
      await click("Run simulation");
      await click("Run demo simulation");
      await expect(page.locator(".plot")).toBeVisible();
      await click("Review changes →");
      await click("Approve & run demo");
      await click("Reports");
      expect(
        JSON.parse(await download(page, "Design report (JSON)")).history[0]
          .sizes[0],
      ).toBe(32);
      expect(await download(page, "Schematic (SVG)")).toContain("28 µm");
      expect(await download(page, "Netlist (CIR)")).toContain("W=28u");
    }
    await click("Projects");
    await page.getByText("Open studio →").first().click();
    await page.locator(".brand").click();
    await expect(page.locator(".chipFlow")).toHaveClass(/still/);
  });
