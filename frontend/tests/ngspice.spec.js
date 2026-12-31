import { readFile } from "node:fs/promises";
import { test, expect } from "@playwright/test";

test("approved revision runs Ngspice, reloads waveforms and exports its report", async ({
  page,
  request,
}) => {
  const api = "http://127.0.0.1:18017/api";
  test.skip(
    !(await (await request.get(api + "/health")).json()).ngspice.available,
    "Ngspice unavailable",
  );
  const project = await (
    await request.post(api + "/projects", {
      data: { name: "Numerical acceptance" },
    })
  ).json();
  const design = await (
    await request.post(api + "/projects/" + project.id + "/designs", {
      data: { design_name: "Oscillator", circuit_type: "analog" },
    })
  ).json();
  const response = await request.post(
    api + "/conversations/" + design.id + "/messages",
    {
      data: {
        text: await readFile("../backend/tests/ic04_prompt.txt", "utf8"),
        request_id: "ring-acceptance",
      },
    },
  );
  const rid = (await response.json()).run.id;
  await expect
    .poll(
      async () =>
        (await (await request.get(api + "/workflows/" + rid)).json()).status,
    )
    .toBe("COMPLETED");
  await request.post(api + "/workflows/" + rid + "/approve");
  await page.goto("/?approved=" + rid + "#studio");
  await page
    .getByRole("button", { name: "Run Simulation", exact: true })
    .first()
    .click();
  await expect(
    page.getByRole("heading", { name: "Transient voltages" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "v(n5)", exact: true }),
  ).toBeVisible();
  const sid = await page.getByLabel("Simulation history").inputValue();
  await page.reload();
  await expect(page.getByLabel("Simulation history")).toHaveValue(sid);
  await page.goto("/?approved=" + rid + "#reports");
  await expect(page.getByRole("heading", { name: "Run " + sid })).toBeVisible();
  const download = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Verification Report (JSON)" })
    .click();
  expect((await download).suggestedFilename()).toContain("verification-report");
});
