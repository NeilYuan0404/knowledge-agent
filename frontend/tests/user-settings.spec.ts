import { expect, test } from "@playwright/test"

test("Account settings show profile and password tabs", async ({ page }) => {
  await page.goto("/settings")
  await expect(page.getByRole("tab", { name: "My profile" })).toHaveAttribute(
    "aria-selected",
    "true",
  )
  await expect(
    page.getByRole("tab", { name: "Password", exact: true }),
  ).toBeVisible()
  await expect(page.getByRole("tab", { name: "Danger zone" })).toHaveCount(0)
})
