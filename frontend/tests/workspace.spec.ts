import { test, expect, type Page } from "@playwright/test";
const password = process.env.E2E_PASSWORD!;
const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
const field = (page: Page, name: string) =>
  page.locator('[name="' + name + '"]');
async function login(page: Page, username = "admin", pass = password) {
  await page.goto("/");
  await field(page, "username").fill(username);
  await field(page, "password").fill(pass);
  await button(page, "Sign in").click();
  await expect(page.locator(".heading h1")).toHaveText(
    "Investigation overview",
  );
}
async function open(page: Page, name: string) {
  if (await button(page, "Menu").isVisible())
    await button(page, "Menu").click();
  await button(page, name).click();
  await expect(page.locator(".heading h1")).toHaveText(
    name === "Overview" ? "Investigation overview" : name,
  );
}
async function create(page: Page, title: string) {
  await open(page, "Investigations");
  await page.getByLabel("Case title").fill(title);
  await page
    .getByLabel("Intelligence question")
    .fill("What do the records show?");
  await button(page, "Create case").click();
  await expect(page.locator(".hero h2")).toHaveText(title);
}
test("complete cited investigation and export", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await login(page);
  await create(page, "Public source review");
  await open(page, "Collection");
  for (const message of [
    "Evidence saved.",
    "Duplicate evidence. Nothing new saved.",
  ]) {
    for (const [key, value] of Object.entries({
      source: "https://example.org",
      subject: "example.org",
      relation: "publishes",
      object: "Notice",
      content: "<svg onload=alert(1)>",
    })) {
      await field(page, key).fill(value);
    }
    await button(page, "Save evidence").click();
    await expect(page.getByText(message, { exact: true })).toBeVisible();
  }
  await field(page, "file").setInputFiles({
    name: "notice.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Example notice"),
  });
  await button(page, "Inspect file").click();
  await expect(page.locator("pre")).toContainText("UTF-8 text");
  await button(page, "Save metadata").click();
  await expect(page.getByText("File metadata saved.")).toBeVisible();
  await open(page, "Evidence vault");
  await button(page, "Verify integrity").click();
  await expect(
    page.getByText("2 of 2 records match both hashes."),
  ).toBeVisible();
  await page.getByLabel("Search evidence").fill("publishes");
  await expect(page.locator(".record")).toHaveCount(1);
  await page.locator(".record").click();
  await expect(page.getByRole("dialog")).toContainText("<svg onload=alert(1)>");
  await button(page, "Close").click();
  await open(page, "Relationships");
  await expect(page.locator("canvas").first()).toBeVisible();
  await button(page, "Zoom in").click();
  await button(page, "Fit").click();
  await page
    .getByLabel("Selected entity")
    .selectOption({ label: "example.org" });
  await expect(page.locator(".scroll button")).toHaveCount(1);
  await page.locator(".scroll button").click();
  await expect(page.getByRole("dialog")).toContainText("Notice");
  await page.keyboard.press("Escape");
  await open(page, "AI assistant");
  const provider = page.getByLabel("Analysis provider");
  await expect(provider).toHaveValue("gemini");
  const selected = page.getByRole("group", { name: "Public observations" });
  await expect(selected.getByRole("checkbox")).toHaveCount(1);
  await expect(selected).not.toContainText("notice.txt");
  await expect(selected).not.toContainText("onload");
  const send = button(page, "Send to Gemini");
  await expect(send).toBeDisabled();
  await selected.getByRole("checkbox").check();
  const consent = page.getByRole("checkbox", { name: /I approve sending/ });
  await consent.check();
  await field(page, "question").fill("Review the notice");
  await expect(send).toBeDisabled();
  await field(page, "api_key").fill("invalid");
  await consent.check();
  await send.click();
  await expect(page.getByText(/Check your Gemini API key/)).toBeVisible();
  await expect(field(page, "api_key")).toHaveValue("");
  await expect(consent).not.toBeChecked();
  await provider.selectOption("ollama");
  await expect(field(page, "question")).toHaveValue("");
  await expect(field(page, "api_key")).toHaveCount(0);
  await button(page, "Run analysis").click();
  await expect(page.getByText(/Local Ollama unavailable/)).toBeVisible();
  await open(page, "Assessments");
  await field(page, "claim").fill("Notice recorded");
  await field(page, "refs").first().check();
  await button(page, "Save finding").click();
  await expect(page.getByText("Notice recorded")).toBeVisible();
  await open(page, "Timeline");
  await page.getByLabel("Event type").selectOption("Finding");
  await expect(page.locator(".event")).toHaveCount(1);
  await page.locator(".event button").click();
  await expect(page.getByRole("dialog")).toContainText("publishes");
  await button(page, "Close").click();
  await open(page, "Reports");
  for (const ext of ["PDF", "CSV", "JSON", "MD"]) {
    const download = page.waitForEvent("download");
    await button(page, "Download " + ext).click();
    const result = await download;
    expect(
      result.suggestedFilename().endsWith("." + ext.toLowerCase()),
    ).toBeTruthy();
    expect(await result.failure()).toBeNull();
  }
  await page.reload();
  await expect(page.locator(".hero h2")).toHaveText("Public source review");
  expect(errors).toEqual([]);
});

test("mobile layout, guided validation and case switching", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  await create(page, "First mobile case");
  await create(page, "Second mobile case");
  await page.getByLabel("Active investigation").selectOption({ index: 1 });
  await expect(page.locator(".hero h2")).toHaveText("First mobile case");
  await page.getByLabel("Public domain").fill("localhost");
  await button(page, "Create and collect").click();
  await expect(page.getByText(/Enter a public domain/)).toBeVisible();
  for (const name of [
    "Investigations",
    "Collection",
    "Evidence vault",
    "Relationships",
    "Timeline",
    "Assessments",
    "AI assistant",
    "Reports",
    "Administration",
    "Account",
  ]) {
    await open(page, name);
    await expect(page.locator(".shell")).not.toHaveAttribute("inert", "");
    expect(
      await page.evaluate(() => document.body.scrollWidth),
    ).toBeLessThanOrEqual(390);
  }
});

test("admin membership, read-only access and password change", async ({
  page,
}) => {
  await login(page);
  await open(page, "Administration");
  await field(page, "username").fill("reader");
  await field(page, "password").fill(password);
  await button(page, "Add member").click();
  await expect(page.getByText("Member created.")).toBeVisible();
  await expect(page.getByText(/admin · member.created/)).toBeVisible();
  await button(page, "Sign out").click();
  await expect(button(page, "Sign in")).toBeVisible();
  await login(page, "reader");
  for (const name of [
    "New investigation",
    "Administration",
    "Collection",
    "AI assistant",
  ])
    await expect(button(page, name)).toHaveCount(0);
  await open(page, "Account");
  await field(page, "current").fill(password);
  for (const key of ["password", "confirm"])
    await field(page, key).fill(password + "new");
  await button(page, "Change password").click();
  await expect(page.getByText(/Password changed/)).toBeVisible();
  await button(page, "Sign out").click();
  await expect(button(page, "Sign in")).toBeVisible();
  await login(page, "reader", password + "new");
});
