import { expect, type Page, test } from "@playwright/test"
import { scriptReply } from "./fakeProvider.ts"
import { randomEmail } from "./utils/random.ts"

/** A unique marker, so parallel tests never share fake-provider scripts. */
const marker = () => randomEmail().split("@")[0]

async function send(page: Page, text: string) {
  const composer = page.getByTestId("composer")
  await composer.fill(text)
  await composer.press("Enter")
}

/** The tokens the usage indicator shows as used this month. */
async function tokensShown(page: Page): Promise<number> {
  const indicator = page.getByTestId("usage-indicator")
  await expect(indicator).toHaveAttribute("data-tokens", /^\d+$/)
  return Number(await indicator.getAttribute("data-tokens"))
}

test("The chat screen shows tokens used this month, updated after each reply", async ({
  page,
  request,
}) => {
  const id = marker()
  await scriptReply(request, {
    match: id,
    usage: { prompt_tokens: 100_000, completion_tokens: 2_345 },
  })
  await page.goto("/")
  const before = await tokensShown(page)
  await expect(page.getByTestId("usage-indicator")).toContainText(
    "tokens this month",
  )

  await send(page, `Hello ${id}`)
  await expect(page.getByTestId("assistant-message")).toHaveText(
    "Scripted reply.",
  )

  // Other tests may spend tokens in parallel, so at least this reply's.
  await expect
    .poll(() => tokensShown(page))
    .toBeGreaterThanOrEqual(before + 102_345)
  const after = await tokensShown(page)
  await expect(page.getByTestId("usage-indicator")).toContainText(
    after.toLocaleString("en-US"),
  )
})

// Checks the label shows. Earlier estimates this month may already show it, so
// whether a reply's estimate is flagged is tested in the backend API tests.
test("Estimated usage is labelled approximate", async ({ page, request }) => {
  const id = marker()
  await scriptReply(request, { match: id, usage: null })
  await page.goto("/")
  await tokensShown(page)

  await send(page, `Hello ${id}`)
  await expect(page.getByTestId("assistant-message")).toHaveText(
    "Scripted reply.",
  )

  await expect(page.getByTestId("usage-indicator")).toContainText("approximate")
})
