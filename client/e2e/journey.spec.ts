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
  await page.route("**/v1/geocode", async (route) => {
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
  await page.screenshot({ path: "e2e-results/1-welcome.png" });

  await enterBirth(page, "2000-11-04", "17:03", "Singapore", "Singapore, Singapore");
  await page.getByRole("button", { name: "Show my chart" }).click();

  await expect(page.getByText("Your chart is ready.")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/UTC\+08:00 \(Asia\/Singapore\)/)).toBeVisible();
  await expect(page.getByText(/2000-11-04 09:03 UTC/)).toBeVisible();
  await expect(page.getByRole("heading", { name: /Where your chart points for career/ })).toBeVisible();
  await expect(page.getByTestId("city-row")).toHaveCount(6);
  await page.waitForTimeout(1200); // let waypoints settle and tiles load before the screenshot
  await page.screenshot({ path: "e2e-results/2-overview.png" });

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
  await page.screenshot({ path: "e2e-results/3-city.png" });

  // Compare two places.
  await page.getByRole("link", { name: "Compare with other places" }).click();
  await page.getByLabel("Add a place").fill("tokyo");
  await page.getByRole("option", { name: /Tokyo/ }).first().click();
  await expect(page.getByTestId("compare-table")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("compare-table").getByRole("columnheader")).toHaveCount(3);
  await page.screenshot({ path: "e2e-results/4-compare.png" });

  // The map section loads with lines and filters.
  await page.getByRole("link", { name: "Map" }).click();
  await expect(page.getByTestId("map")).toBeVisible();
  await page.waitForTimeout(1200);
  await page.screenshot({ path: "e2e-results/5-map.png" });

  // The method page is honest about status.
  await page.getByRole("link", { name: "How it works" }).click();
  await expect(page.getByText(/draft, unvalidated/)).toBeVisible();

  // Reload restores the chart from this browser.
  await page.reload();
  await expect(page.getByText("Your chart is ready.")).toBeVisible({ timeout: 30_000 });

  // Forgetting returns to the empty state.
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Forget my details" }).click();
  await expect(page.getByText("Your chart appears here")).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("astrolocator.profile.v1"))).toBeNull();
});

test("a repeated clock time asks which one it was", async ({ page }) => {
  await page.goto("/");
  await enterBirth(page, "2021-10-31", "01:30", "London", "London, England, United Kingdom");
  await page.getByRole("button", { name: "Show my chart" }).click();
  await expect(page.getByText("That clock time happened twice")).toBeVisible();
  await page.screenshot({ path: "e2e-results/6-ambiguous.png" });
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
