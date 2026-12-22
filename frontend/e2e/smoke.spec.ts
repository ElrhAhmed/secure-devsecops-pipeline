import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const sample = (name: string) => fileURLToPath(new URL(`../../tests/samples/${name}`, import.meta.url));

async function expectAccessible(page: Page) {
  // Colours are only meaningful once the opening animations are over.
  await page.waitForFunction(() => document.getAnimations().every(({ playState }) => playState !== "running"));
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(violations.map(({ id, nodes }) => `${id}: ${nodes.map(({ html }) => html).join(" ")}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
}

test.beforeEach(({ page }) => {
  page.on("console", (message) => {
    if (message.text().includes("Content Security Policy")) throw new Error(message.text());
  });
});

test("starts a new project", async ({ page }, { project }) => {
  await page.goto("/");
  await expect(page.locator(".code-path")).toHaveText("Dockerfile");
  await expectAccessible(page);

  await page.goto("/new");
  await page.getByLabel("Name", { exact: true }).fill("Payments API");
  await expect(page.locator(".code-path")).toHaveText("Dockerfile");
  await page.getByRole("checkbox", { name: "PostgreSQL" }).check();
  if (project.name === "phone") await page.getByRole("button", { name: /^Files/ }).click();
  await expect(page.locator(".code-path")).toHaveText("app/database.py");
  await expectAccessible(page);

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download zip" }).click();
  expect((await download).suggestedFilename()).toBe("payments-api.zip");
  await expect(page.getByRole("dialog")).toContainText("docker compose up --build");
  await expectAccessible(page);
});

test("puts an existing project in Docker", async ({ page }) => {
  await page.goto("/existing");
  await expectAccessible(page);
  await page.getByTestId("folder").setInputFiles(sample("script-bare"));

  await expect(page.getByRole("heading", { name: "How script-bare runs" })).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Create the Docker files" }).click();
  await expect(page.getByLabel("Python version")).toBeFocused();
  await page.getByLabel("Python version").selectOption("3.9");
  await page.getByRole("button", { name: "Create the Docker files" }).click();

  await expect(page.getByRole("heading", { name: "Docker files for script-bare" })).toBeVisible();
  await expectAccessible(page);
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download zip" }).click();
  expect((await download).suggestedFilename()).toBe("script-bare-docker.zip");
});
