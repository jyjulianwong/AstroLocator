import { readFileSync } from "node:fs";
import { type Page, expect, test } from "@playwright/test";

const SINGAPORE = {
  name: "Singapore",
  label: "Singapore, Singapore",
  latitude: 1.2833,
  longitude: 103.8508,
  country_code: "SG",
  timezone: "Asia/Singapore",
  population: 5000000,
};
const LONDON = {
  name: "London",
  label: "London, England, United Kingdom",
  latitude: 51.5085,
  longitude: -0.1257,
  country_code: "GB",
  timezone: "Europe/London",
  population: 8900000,
};

async function mockGeocoder(page: Page) {
  await page.route("**/astrocartography/v1/geocode", async (route) => {
    const body = route.request().postDataJSON() as { query: string };
    const place = /lon/i.test(body.query) ? LONDON : SINGAPORE;
    await route.fulfill({ json: { places: [place] } });
  });
}

async function enterBirth(page: Page, date: string, time: string, query: string, option: string) {
  await page.getByLabel("Date of birth").fill(date);
  await page.getByLabel("Time of birth").fill(time);
  await page.getByLabel("Place of birth").fill(query);
  await page.getByRole("option", { name: option }).click();
}

test.beforeEach(async ({ page }) => {
  await mockGeocoder(page);
});

test("from birth details to a place's reasons, a comparison, and back after reload", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Your chart appears here")).toBeVisible();
  await page.screenshot({ path: "integration-results/1-welcome.png" });

  await page.getByLabel("Your name").fill("Sam");
  await enterBirth(page, "2000-11-04", "17:03", "Singapore", "Singapore, Singapore");
  // The name is for show only: no request may carry it.
  const bodies: string[] = [];
  page.on("request", (request) => bodies.push(request.postData() ?? ""));
  await page.getByRole("button", { name: "Show my chart" }).click();

  await expect(page.getByText("Sam, your chart is ready.")).toBeVisible({ timeout: 30_000 });
  expect(bodies.join("")).not.toContain("Sam");
  await expect(page.getByText(/UTC\+08:00 \(Asia\/Singapore\)/)).toBeVisible();
  await expect(page.getByText(/2000-11-04 09:03 UTC/)).toBeVisible();
  await expect(page.getByRole("heading", { name: /Where Sam’s chart points for career/ })).toBeVisible();
  await expect(page.getByTestId("city-row")).toHaveCount(6);
  await page.waitForTimeout(1200); // let waypoints settle and tiles load before the screenshot
  await page.screenshot({ path: "integration-results/2-overview.png" });

  // Switching goal changes the list without recalculating the chart.
  const careerFirst = await page.getByTestId("city-row").first().innerText();
  await page.getByRole("tab", { name: "Love" }).click();
  await expect(page.getByRole("heading", { name: /for love/ })).toBeVisible();
  await expect.poll(async () => page.getByTestId("city-row").first().innerText()).not.toBe(careerFirst);

  // A place explains itself: every contribution names a line, a distance and a meaning.
  await page.getByTestId("city-row").first().getByRole("link").first().click();
  await expect(page.getByTestId("city-detail")).toBeVisible();
  const contributions = page.getByTestId("contribution");
  await expect(contributions.first()).toContainText(/at [\d.,]+ km/);
  await expect(contributions.first()).toContainText("Traditionally linked to");
  await page.screenshot({ path: "integration-results/3-city.png" });

  // Compare two places.
  await page.getByRole("link", { name: "Compare with other places" }).click();
  await page.getByLabel("Add a place").fill("tokyo");
  await page.getByRole("option", { name: /Tokyo/ }).first().click();
  await expect(page.getByTestId("compare-table")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("compare-table").getByRole("columnheader")).toHaveCount(3);
  await page.screenshot({ path: "integration-results/4-compare.png" });

  // The map section loads with lines and filters.
  await page.getByRole("link", { name: "Map" }).click();
  await expect(page.getByTestId("map")).toBeVisible();
  await page.waitForTimeout(1200);
  await page.screenshot({ path: "integration-results/5-map.png" });

  // The method page is honest about status.
  await page.getByRole("link", { name: "How it works" }).click();
  await expect(page.getByText(/draft, unvalidated/)).toBeVisible();

  // Reload restores the chart from this browser.
  await page.reload();
  await expect(page.getByText("Sam, your chart is ready.")).toBeVisible({ timeout: 30_000 });

  // Forgetting returns to the empty state.
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Forget my details" }).click();
  await expect(page.getByText("Your chart appears here")).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("astrolocator.profile.v1"))).toBeNull();
  expect(await page.evaluate(() => localStorage.getItem("astrolocator.name.v1"))).toBeNull();
});

test("a repeated clock time asks which one it was", async ({ page }) => {
  await page.goto("/");
  await enterBirth(page, "2021-10-31", "01:30", "London", "London, England, United Kingdom");
  await page.getByRole("button", { name: "Show my chart" }).click();
  await expect(page.getByText("That clock time happened twice")).toBeVisible();
  await page.screenshot({ path: "integration-results/6-ambiguous.png" });
  await page.getByRole("button", { name: /The second time/ }).click();
  await expect(page.getByText("Your chart is ready.")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/2021-10-31 01:30 UTC/)).toBeVisible();
});

test("a time that never existed is explained", async ({ page }) => {
  await page.goto("/");
  await enterBirth(page, "2021-03-28", "01:30", "London", "London, England, United Kingdom");
  await page.getByRole("button", { name: "Show my chart" }).click();
  await expect(page.getByRole("alert")).toContainText("does not exist");
});

test("not knowing the birth time is explained, not calculated", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("I don't know it").check();
  await expect(page.getByText(/Without a birth time the map can't be placed/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Show my chart" })).toBeDisabled();
});

test("an approximate time offers a stability check", async ({ page }) => {
  await page.goto("/");
  await enterBirth(page, "2000-11-04", "17:03", "Singapore", "Singapore, Singapore");
  await page.getByLabel("I know it roughly").check();
  await page.getByLabel("How close is it?").selectOption("15");
  await page.getByRole("button", { name: "Show my chart" }).click();
  await expect(page.getByText("Your chart is ready.")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: /Check how stable/ }).click();
  await expect(page.getByTestId("stability")).toBeVisible({ timeout: 60_000 });
});

async function readyChart(page: Page) {
  await page.goto("/");
  await enterBirth(page, "2000-11-04", "17:03", "Singapore", "Singapore, Singapore");
  await page.getByRole("button", { name: "Show my chart" }).click();
  await expect(page.getByText("Your chart is ready.")).toBeVisible({ timeout: 30_000 });
}

test("the assistant answers with a card whose button opens the place in the chart", async ({ page }) => {
  await readyChart(page);
  await expect(page.getByRole("list", { name: "Suggested questions" })).toBeVisible();

  await page.getByLabel("Ask about your results").fill("What are the best places for career?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByTestId("user-message")).toContainText("best places for career");
  await expect(page.getByTestId("assistant-message")).toContainText("top places for career", { timeout: 30_000 });

  // The A2UI card is rendered by the stock renderer, from messages the server built.
  const card = page.getByTestId("a2ui-surface");
  await expect(card).toContainText("Best places for career");
  await expect(card.getByRole("button", { name: /Open / }).first()).toBeVisible();
  await page.screenshot({ path: "integration-results/7-chat-card.png" });

  const firstName = (await card.getByRole("button", { name: /Open / }).first().innerText()).replace("Open ", "");
  await card.getByRole("button", { name: /Open / }).first().click();
  await expect(page).toHaveURL(/#\/city\//);
  await expect(page.getByTestId("city-detail")).toContainText(firstName);
});

test("a cited answer shows where each figure comes from", async ({ page }) => {
  await readyChart(page);
  await page.getByLabel("Ask about your results").fill("Tell me about Paris");
  await page.getByRole("button", { name: "Send" }).click();
  const reply = page.getByTestId("assistant-message");
  await expect(reply).toContainText("Paris shows a clear set of influences", { timeout: 30_000 });
  await reply.getByRole("button", { name: "Show evidence 1" }).click();
  await expect(reply.getByText(/Where this comes from/)).toBeVisible();
  await expect(reply.getByRole("listitem").first()).toContainText(/km from Paris/);
  await page.screenshot({ path: "integration-results/8-chat-evidence.png" });
});

test("an answer with invented figures never reaches the person", async ({ page }) => {
  await readyChart(page);
  await page.getByLabel("Ask about your results").fill("Please invent something");
  await page.getByRole("button", { name: "Send" }).click();
  const reply = page.getByTestId("assistant-message");
  await expect(reply).toContainText("I can't back that up", { timeout: 30_000 });
  await expect(reply).not.toContainText("88%");
  await expect(reply).not.toContainText("3 km");
});

test("the comparison card opens the full comparison", async ({ page }) => {
  await readyChart(page);
  await page.getByLabel("Ask about your results").fill("Compare two places for me");
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByTestId("a2ui-surface").getByRole("button", { name: "Open the full comparison" }).click({ timeout: 30_000 });
  await expect(page.getByTestId("compare-table")).toBeVisible({ timeout: 15_000 });
});

test("asking the assistant to offer choices uses A2UI buttons", async ({ page }) => {
  await readyChart(page);
  await page.getByLabel("Ask about your results").fill("Please offer me a choice, which next?");
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByTestId("a2ui-surface").getByRole("button", { name: "Love" }).click({ timeout: 30_000 });
  // The pick comes back as the person's next message.
  await expect(page.getByTestId("user-message").last()).toHaveText("Love");
});

test("the favicon and app icons are served and declared for every platform", async ({ page, request }) => {
  await page.goto("/");
  const hrefs = await page.locator("link[rel~='icon'], link[rel='apple-touch-icon'], link[rel='manifest']").evaluateAll(
    (links) => links.map((l) => l.getAttribute("href")),
  );
  for (const expected of ["favicon.ico", "favicon-32x32.png", "favicon-16x16.png", "apple-touch-icon.png", "site.webmanifest"]) {
    expect(hrefs.some((h) => h?.endsWith(expected))).toBe(true);
  }
  await expect(page.locator("meta[name='theme-color']")).toHaveAttribute("content", "#090A1C");

  // Every referenced file resolves, with an image content type for the icons.
  for (const href of hrefs) {
    const response = await request.get(new URL(href as string, page.url()).toString());
    expect(response.ok(), `${href} should load`).toBe(true);
  }
  const manifest = await (await request.get("/site.webmanifest")).json();
  expect(manifest.short_name).toBe("AstroLocator");
  const purposes = manifest.icons.map((i: { purpose: string }) => i.purpose);
  expect(purposes).toContain("any");
  expect(purposes).toContain("maskable");
  for (const icon of manifest.icons) {
    const response = await request.get(`/${icon.src}`);
    expect(response.headers()["content-type"]).toContain("image/png");
  }
  // The old drawn SVG must be gone: a linked SVG would override the globe in modern browsers.
  expect((await request.get("/favicon.svg")).headers()["content-type"] ?? "").not.toContain("svg");
});

test("a gateway timeout from a cold start is explained, and the next try works", async ({ page }) => {
  await readyChart(page);
  let calls = 0;
  await page.route("**/agent/v1/chat", async (route) => {
    calls += 1;
    if (calls === 1) {
      await route.fulfill({ status: 503, contentType: "application/json", body: '{"message":"Service Unavailable"}' });
    } else {
      await route.fallback();
    }
  });
  await page.getByLabel("Ask about your results").fill("Hello there");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "waking up or busy" })).toBeVisible();
  await page.getByLabel("Ask about your results").fill("Hello again");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByTestId("assistant-message").last()).toContainText("Happy to help");
});

test("a restriction from the API replaces the app with the error page", async ({ page }) => {
  // The body the server sends (src/astrolocator/servers/common/restrictions.py); locally it never refuses.
  await page.route("**/astrocartography/v1/framework", (route) =>
    route.fulfill({
      status: 403,
      json: {
        detail: {
          restricted: true,
          code: "region_blocked",
          title: "Not available in your region",
          message: "AstroLocator is currently only available in the United Kingdom.",
        },
      },
    }),
  );
  await page.goto("/");

  await expect(page.getByRole("alert")).toContainText("Not available in your region");
  await expect(page.getByLabel("Date of birth")).toHaveCount(0);
  await page.waitForTimeout(800); // let the entrance animation finish
  await page.screenshot({ path: "integration-results/restricted.png" });
});

test("the report downloads as a PDF, with birth details only if asked for", async ({ page }) => {
  await readyChart(page);
  await expect(page.getByLabel("Include my birth date, time and place")).not.toBeChecked();
  await page.getByRole("button", { name: "Create PDF report" }).click();
  const downloading = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download PDF" }).click({ timeout: 30_000 });
  const download = await downloading;
  expect(download.suggestedFilename()).toBe("astrolocator-report.pdf");
  await download.saveAs("integration-results/report.pdf");
  expect(readFileSync("integration-results/report.pdf").subarray(0, 5).toString()).toBe("%PDF-");
  // Changing what goes in the file discards the old one.
  await page.getByLabel("Include my birth date, time and place").check();
  await expect(page.getByRole("button", { name: "Create PDF report" })).toBeVisible();
});

test("asking the assistant for an export downloads the report", async ({ page }) => {
  await readyChart(page);
  const downloading = page.waitForEvent("download", { timeout: 30_000 });
  await page.getByLabel("Ask about your results").fill("Export my data please");
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByTestId("a2ui-surface").getByRole("button", { name: "Download PDF" }).click();
  expect((await downloading).suggestedFilename()).toBe("astrolocator-report.pdf");
  await expect(page.getByTestId("chat-report").getByRole("link", { name: "Download PDF" })).toBeVisible();
});

for (const [label, size] of [
  ["desktop", { width: 1440, height: 900 }],
  ["mobile", { width: 390, height: 844 }],
] as const) {
  test(`the calculating overlay covers the whole screen on ${label}`, async ({ page }) => {
    await page.setViewportSize(size);
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    await page.route("**/astrocartography/v1/chart", async (route) => {
      await gate;
      await route.continue();
    });
    await page.goto("/");
    await enterBirth(page, "2000-11-04", "17:03", "Singapore", "Singapore, Singapore");
    await page.getByRole("button", { name: "Show my chart" }).click();

    const overlay = page.getByTestId("calculating-overlay");
    await expect(overlay).toBeVisible();
    await expect(overlay.getByText("Calculating your chart")).toBeVisible();
    const box = await overlay.boundingBox();
    expect(box).toMatchObject({ x: 0, y: 0, width: size.width, height: size.height });
    await page.screenshot({ path: `integration-results/calculating-${label}.png` });

    release();
    await expect(overlay).toBeHidden({ timeout: 30_000 });
  });
}
