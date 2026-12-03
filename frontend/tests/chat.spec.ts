import { expect, test } from "@playwright/test"
import { receivedRequests, scriptReply } from "./fakeProvider.ts"
import { randomEmail } from "./utils/random.ts"

/** A unique marker, so parallel tests never share fake-provider scripts. */
const marker = () => randomEmail().split("@")[0]

test("Chat is the main screen after login", async ({ page }) => {
  await page.goto("/")

  await expect(page.getByTestId("composer")).toBeVisible()
})

test("Sending a Message shows the reply streaming in", async ({
  page,
  request,
}) => {
  const id = marker()
  await scriptReply(request, {
    match: id,
    chunks: ["First part, ", "second part, ", "last part."],
    delay_seconds: 1,
  })
  await page.goto("/")

  await page.getByTestId("composer").fill(`Tell me about ${id}`)
  await page.getByTestId("composer").press("Enter")

  await expect(page.getByTestId("owner-message")).toHaveText(
    `Tell me about ${id}`,
  )
  const reply = page.getByTestId("assistant-message").last()
  await expect(reply).toContainText("First part,")
  await expect(reply).not.toContainText("last part.")
  await expect(reply).toHaveText("First part, second part, last part.")
  await expect(page.getByTestId("composer")).toHaveValue("")
})

test("Shift+Enter adds a new line instead of sending", async ({
  page,
  request,
}) => {
  const id = marker()
  await page.goto("/")
  const composer = page.getByTestId("composer")

  await composer.fill(`line one ${id}`)
  await composer.press("Shift+Enter")
  await composer.pressSequentially("line two")
  await expect(page.getByTestId("assistant-message")).toHaveCount(0)
  await composer.press("Enter")

  await expect(page.getByTestId("assistant-message")).toHaveCount(1)
  const [sent] = await receivedRequests(request, id)
  expect(sent.at(-1)?.content).toBe(`line one ${id}\nline two`)
})

test("Follow-up Messages include the earlier Messages", async ({
  page,
  request,
}) => {
  const id = marker()
  await page.goto("/")
  const composer = page.getByTestId("composer")

  await composer.fill(`What is RDMA? ${id}`)
  await composer.press("Enter")
  await expect(page.getByTestId("assistant-message")).toHaveText(
    `You said: What is RDMA? ${id}`,
  )
  await composer.fill(`And why use it? ${id}`)
  await composer.press("Enter")
  await expect(page.getByTestId("assistant-message")).toHaveCount(2)
  await expect(page.getByTestId("assistant-message").last()).toHaveText(
    `You said: And why use it? ${id}`,
  )

  const requests = await receivedRequests(request, `And why use it? ${id}`)
  expect(requests).toHaveLength(1)
  expect(requests[0].slice(1)).toEqual([
    { role: "user", content: `What is RDMA? ${id}` },
    { role: "assistant", content: `You said: What is RDMA? ${id}` },
    { role: "user", content: `And why use it? ${id}` },
  ])
})

test("A provider failure is shown instead of a reply", async ({
  page,
  request,
}) => {
  const id = marker()
  await scriptReply(request, { match: id, fail_status: 500 })
  await page.goto("/")

  await page.getByTestId("composer").fill(`Hello ${id}`)
  await page.getByTestId("composer").press("Enter")

  await expect(page.getByRole("alert")).toContainText(
    "The model provider failed",
  )
})
