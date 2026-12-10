const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium, firefox, webkit } = require(process.env.VEYRA_PLAYWRIGHT_MODULE || "playwright-core");

const [engine, fixturesPath] = process.argv.slice(2);
const fixture = JSON.parse(fs.readFileSync(fixturesPath, "utf8"))[engine];
const origin = process.env.VEYRA_BUILDER_TEST_ORIGIN || "http://127.0.0.1:8112";
const browserType = { chrome: chromium, firefox, webkit }[engine];
const launch = engine === "chrome" && process.env.VEYRA_CHROME_EXECUTABLE
  ? { executablePath: process.env.VEYRA_CHROME_EXECUTABLE } : {};

async function checkWidths(page) {
  for (const width of [320, 390, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), "Overflow at " + width);
  }
}

(async () => {
  const browser = await browserType.launch(launch);
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 900 }, reducedMotion: "reduce" });
    const pageErrors = [];
    page.on("pageerror", error => pageErrors.push(error.name));
    const accountPage = await browser.newPage({ viewport: { width: 390, height: 900 }, reducedMotion: "reduce" });
    await accountPage.goto(origin + "/register/");
    await accountPage.locator("input[name=first_name]").fill("Browser signup");
    await accountPage.locator("input[name=email]").fill("signup-" + engine + "@example.invalid");
    await accountPage.locator("input[name=password1]").fill("Passphrase-For-Synthetic-Signup-2026!");
    await accountPage.locator("input[name=password2]").fill("Passphrase-For-Synthetic-Signup-2026!");
    await accountPage.locator("form button[type=submit]").first().click();
    await accountPage.getByRole("heading", { name: "Your account is ready" }).waitFor();
    await checkWidths(accountPage);
    await accountPage.getByRole("link", { name: "Sign in" }).click();
    await accountPage.locator("input[name=email]").fill("signup-" + engine + "@example.invalid");
    await accountPage.locator("input[name=password]").fill("Passphrase-For-Synthetic-Signup-2026!");
    await accountPage.locator("form button[type=submit]").first().click();
    await accountPage.waitForURL("**/app/");
    await accountPage.close();

    await page.goto(origin + "/password-reset/");
    await page.locator("input[name=email]").fill(fixture.email);
    await page.locator("form button[type=submit]").first().click();
    await page.waitForURL("**/password-reset/done/");
    await checkWidths(page);
    const paymentsPath = fixture.root + "payments/";
    await page.goto(origin + "/login/?next=" + encodeURIComponent(paymentsPath));
    await page.locator("input[name=email]").fill(fixture.email);
    await page.locator("input[name=password]").fill(fixture.password);
    await page.locator("form button[type=submit]").first().click();
    await page.waitForURL(url => url.pathname === paymentsPath, {waitUntil: "domcontentloaded"});
    const form = page.locator("form[data-provider-form]");
    if (!await form.isVisible()) {
      await page.getByText("Save or replace credentials", {exact: true}).click();
    }
    await form.locator("[name=provider]").selectOption("bca_qris");
    await form.locator("[name=environment]").selectOption("sandbox");
    await form.locator("[name=merchant_id]").fill("qa-merchant-" + engine);
    await form.locator("[name=client_id]").fill("synthetic-client-id");
    const clientSecret = "Synthetic-Browser-Key-" + engine;
    await form.locator("[name=client_secret]").fill(clientSecret);
    await form.getByRole("button", { name: "Encrypt and save" }).click();
    await page.getByText("Awaiting verification").waitFor();
    assert(!((await page.content()).includes(clientSecret)), "Credential appeared in the rendered page.");
    await page.getByRole("button", { name: "Verify connection" }).click();
    await page.getByText("Provider approval required", { exact: true }).waitFor();
    await checkWidths(page);
    await page.goto(origin + fixture.root + "pos/");
    await page.getByRole("heading", {name: "Orders & POS"}).waitFor();
    await checkWidths(page);
    await page.setViewportSize({ width: 390, height: 844 });
    const menu = page.locator("[data-business-menu] > summary");
    await menu.focus();
    await menu.press("Enter");
    const nav = page.getByRole("navigation", { name: "Business navigation" });
    const current = nav.getByRole("link", { name: "Orders & POS" });
    assert.equal(await current.getAttribute("aria-current"), "page");
    await current.press("Escape");
    assert(await menu.evaluate(element => element === document.activeElement && !element.parentElement.open));
    const createOrder = page.getByRole("button", { name: "Create order" });
    const actions = page.locator("[data-pos-actions]");
    const liveQueue = page.getByText("Live orders connected · queue synchronized", { exact: true });
    await liveQueue.waitFor();
    assert.equal(await actions.evaluate(element => getComputedStyle(element).position), "sticky");
    assert(await actions.evaluate(element => element.getBoundingClientRect().bottom <= innerHeight));
    assert(await createOrder.isDisabled(), "Empty order must be blocked.");
    await page.getByLabel("Order location").selectOption({ label: "Main location" });
    await page.getByText("Product options and prices are current.", { exact: true }).waitFor();
    const search = page.getByRole("searchbox", { name: "Find a product" });
    await search.fill("no matching product");
    await page.getByText("No products match. Try another name or reset the filters.").waitFor();
    await page.getByRole("button", { name: "Reset filters" }).click();
    await page.getByRole("button", { name: "Increase quantity of Butter croissant" }).click();
    await page.getByRole("link", { name: "Review order 1" }).click();
    assert.equal(new URL(page.url()).hash, "#pos-current-order");
    await page.getByText("1 × Butter croissant", { exact: true }).waitFor();
    await createOrder.click();
    await page.getByText(/Order [a-f0-9]+ created\./).waitFor();
    await liveQueue.waitFor();
    const order = page.locator("[data-order-id]").first();
    await order.locator("[data-tender-section] > summary").click();
    await order.getByLabel("Cash received (Rp)").fill("30000");
    await order.getByRole("button", { name: "Record payment" }).click();
    await liveQueue.waitFor();
    await order.getByRole("link", { name: "Preview / Print receipt" }).click();
    await page.waitForURL("**/receipt/");
    await page.goto(origin + fixture.root);
    await page.locator("main h1").first().waitFor();
    await checkWidths(page);
    assert.deepEqual(pageErrors, []);
    console.log(engine + " passed signup recovery, merchant configuration, keyboard navigation, POS filtering, checkout, cash tender, receipt and Management fit.");
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
