import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";

const base = process.env.QUALISYNC_URL || "http://127.0.0.1:8080";

async function signIn(page, username) {
  const password = process.env["BOOTSTRAP_" + username.toUpperCase() + "_PASSWORD"];
  expect(typeof password).toBe("string");
  await page.goto(base);
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Operations overview" })).toBeVisible();
}

test("analyst can open the lab and trace a recent transaction", async ({ page }) => {
  await signIn(page, "analyst");
  const navigation = page.getByRole("navigation");
  await expect(navigation.getByRole("link", { name: "Security Operations" })).toHaveCount(0);
  await navigation.getByRole("link", { name: "Simulation Lab" }).click();
  await expect(page.getByRole("button", { name: "Trigger failure" })).toBeEnabled();
  await navigation.getByRole("link", { name: "Transaction Explorer" }).click();
  await page.getByRole("table").getByRole("link").first().click();
  await expect(page.getByRole("heading", { name: "Delivery timeline" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Verified", exact: true })).toBeVisible();
});

test("auditor has read-only lab controls and can view audit navigation", async ({ page }) => {
  await signIn(page, "auditor");
  const navigation = page.getByRole("navigation");
  await expect(navigation.getByRole("link", { name: "Audit Logs" })).toBeVisible();
  await navigation.getByRole("link", { name: "Simulation Lab" }).click();
  await expect(page.getByRole("button", { name: "Trigger failure" })).toBeDisabled();
  await expect(page.getByText("Your role has read-only access to these controls.")).toBeVisible();
  await navigation.getByRole("link", { name: "Integrations" }).click();
  await expect(page.getByText(/^Maximum delivery attempts \d+$/)).toBeVisible();
  await expect(page.getByRole("button", { name: /(?:Pause|Resume) intake/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByLabel("Username")).toBeVisible();
});

test("integration engineer can configure the delivery policy", async ({ page }) => {
  await signIn(page, "integration");
  await page.getByRole("navigation").getByRole("link", { name: "Integrations" }).click();
  await expect(page.getByRole("button", { name: /(?:Pause|Resume) intake/ })).toBeEnabled();
  const limit = page.getByRole("spinbutton", { name: "Maximum delivery attempts" });
  await expect(limit).toHaveValue(/^[1-6]$/);
  await limit.fill(await limit.inputValue() === "1" ? "2" : "1");
  await expect(page.getByRole("button", { name: "Save limit" })).toBeEnabled();
});

function slaFixture(action, id) {
  execFileSync("docker", ["compose", "exec", "-T", "api", "python", "-", action, id], {
    input: readFileSync(new URL("./sla-fixture.py", import.meta.url)),
    timeout: 15_000,
  });
}

async function openInbox(page) {
  const response = page.waitForResponse(result =>
    new URL(result.url()).pathname === "/api/v1/notifications" &&
    result.request().method() === "GET");
  await page.getByRole("link", { name: "Notifications" }).click();
  const result = await response;
  expect(result.ok()).toBeTruthy();
  await expect(page.getByRole("heading", { name: "Inbox" })).toBeVisible();
  return result.json();
}

test("assigned operator can open and read an SLA alert privately", async ({ page, browser }) => {
  test.setTimeout(100_000);
  const id = randomUUID();
  const path = "/incidents/" + id;
  const alert = page.getByRole("link", { name: "Incident SLA breached", exact: true })
    .and(page.locator(`[href="${path}"]`));
  const row = page.getByRole("listitem").filter({ has: alert });

  try {
    slaFixture("seed", id);
    await signIn(page, "analyst");
    await openInbox(page);
    await expect(alert).toBeVisible({ timeout: 55_000 });
    await expect(alert).toHaveCount(1);
    await alert.click();
    await expect(page).toHaveURL(base + path);
    await expect(page.getByRole("heading", { name: "SLA browser verification" })).toBeVisible();
    await expect(page.getByText("SLA breached", { exact: true })).toBeVisible();

    await openInbox(page);
    await row.getByRole("button", { name: "Mark as read" }).click();
    await expect(row.getByText("Read", { exact: true })).toBeVisible();
    await signIn(page, "analyst");
    await openInbox(page);
    await expect(row.getByText("Read", { exact: true })).toBeVisible();
    await expect(alert).toHaveCount(1);

    const otherContext = await browser.newContext();
    try {
      const otherPage = await otherContext.newPage();
      await signIn(otherPage, "integration");
      const inbox = await openInbox(otherPage);
      expect(inbox).not.toEqual(expect.arrayContaining([
        expect.objectContaining({ target: id }),
      ]));
      await expect(otherPage.locator(`[href="${path}"]`)).toHaveCount(0);
    } finally {
      await otherContext.close();
    }
  } finally {
    slaFixture("cleanup", id);
  }
});
