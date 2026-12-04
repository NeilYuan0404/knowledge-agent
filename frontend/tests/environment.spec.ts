import { expect, test } from "@playwright/test"

test("The app is tested on an origin that is not a secure context, as in CI", async ({
  page,
}) => {
  await page.goto("/")

  // Over plain HTTP (CI, or the app opened by IP) browser APIs that need
  // HTTPS don't exist. Testing on such an origin catches code that uses them.
  expect(await page.evaluate(() => window.isSecureContext)).toBe(false)
})
