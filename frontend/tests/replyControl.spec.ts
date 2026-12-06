import { expect, type Page, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { receivedRequests, scriptReply } from "./fakeProvider.ts"
import { randomEmail } from "./utils/random.ts"

/** A unique marker, so parallel tests never share fake-provider scripts. */
const marker = () => randomEmail().split("@")[0]

async function send(page: Page, text: string) {
  const composer = page.getByTestId("composer")
  await composer.fill(text)
  await composer.press("Enter")
}

test("Streaming follows the bottom and preserves the position when reading above it", async ({
  page,
  request,
}) => {
  const id = marker()
  const lines = Array.from({ length: 100 }, () => "A line worth reviewing.")
  await scriptReply(request, {
    match: id,
    chunks: [
      lines.join("\n\n"),
      "\n\nA chunk while reading.",
      "\n\nA chunk after returning to the bottom.",
      "\n\nThe last streaming chunk.",
    ],
    delay_seconds: 2,
  })
  await page.goto("/")
  await send(page, `Review ${id}`)

  const reply = page.getByTestId("assistant-message")
  const pane = page.getByTestId("message-pane")
  const distanceFromBottom = () =>
    pane.evaluate((el) => el.scrollHeight - el.clientHeight - el.scrollTop)

  await expect(reply).toContainText(lines[0])
  await expect.poll(distanceFromBottom).toBeLessThanOrEqual(1)
  await pane.evaluate((el) => {
    el.scrollTop = 0
  })
  await expect(reply).toContainText("A chunk while reading.")
  expect(await pane.evaluate((el) => el.scrollTop)).toBe(0)

  await pane.evaluate((el) => {
    el.scrollTop = el.scrollHeight - el.clientHeight - 16
  })
  await expect(reply).toContainText("A chunk after returning to the bottom.")
  await expect.poll(distanceFromBottom).toBeLessThanOrEqual(1)

  await pane.evaluate((el) => {
    el.scrollTop = 0
  })
  await expect(reply).toContainText("The last streaming chunk.")
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible()
  expect(await pane.evaluate((el) => el.scrollTop)).toBe(0)

  await page.reload()
  await expect(reply).toContainText("The last streaming chunk.")
  await expect.poll(distanceFromBottom).toBeLessThanOrEqual(1)
})

test("Assistant Markdown renders with indented R code while streaming and after reload", async ({
  page,
  request,
}) => {
  const id = marker()
  const code = "if (ready) {\n  summary(model)\n}\n"
  await scriptReply(request, {
    match: id,
    chunks: [
      `## Analysis plan\n\n- Fit the model\n- Review estimates\n\n\`\`\`r\n${code}`,
      "```\n\n[Unsafe link](javascript:alert(1))\n\n<b>Raw HTML</b>",
    ],
    delay_seconds: 2,
  })
  await page.goto("/")
  await send(page, `Show an analysis plan ${id}`)

  const reply = page.getByTestId("assistant-message")
  const heading = reply.getByRole("heading", {
    name: "Analysis plan",
    level: 2,
  })
  const list = reply.getByRole("listitem")
  const block = reply.locator("pre code.language-r")
  await expect(heading).toBeVisible()
  await expect(list).toHaveText(["Fit the model", "Review estimates"])
  expect(await block.textContent()).toBe(code)
  await expect(page.getByRole("button", { name: "Stop" })).toBeVisible()

  const link = reply.getByText("Unsafe link", { exact: true })
  await expect(link).toBeVisible()
  await expect(link).not.toHaveAttribute("href", /javascript:/i)
  await expect(reply.locator("b")).toHaveCount(0)
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible()
  await page.reload()

  await expect(heading).toBeVisible()
  await expect(list).toHaveText(["Fit the model", "Review estimates"])
  expect(await block.textContent()).toBe(code)
})

test("Stop ends a streaming reply, keeping its text, and survives a reload", async ({
  page,
  request,
}) => {
  const id = marker()
  await scriptReply(request, {
    match: id,
    chunks: ["The start ", "and never the end."],
    delay_seconds: 10,
  })
  await page.goto("/")
  await send(page, `Tell me ${id}`)
  const reply = page.getByTestId("assistant-message")
  await expect(reply).toHaveText("The start")
  await expect(page.getByRole("button", { name: "Send" })).toHaveCount(0)

  await page.getByRole("button", { name: "Stop" }).click()

  await expect(page.getByTestId("message-status")).toHaveText("Stopped")
  await expect(page.getByRole("button", { name: "Stop" })).toHaveCount(0)
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible()
  await page.reload()
  await expect(reply).toHaveText("The start")
  await expect(page.getByTestId("message-status")).toHaveText("Stopped")
})

test("A provider failure shows a distinct error, and Retry resends the last owner Message", async ({
  page,
  request,
}) => {
  const id = marker()
  await scriptReply(request, {
    match: id,
    fail_status: 500,
    fail_times: 1,
    chunks: ["Better ", "luck this time."],
  })
  await page.goto("/")
  await send(page, `Please answer ${id}`)

  const error = page.getByRole("alert")
  await expect(error).toContainText("The model provider failed to reply.")
  await page.reload()
  await expect(error).toContainText("The model provider failed to reply.")

  await error.getByRole("button", { name: "Retry" }).click()

  await expect(page.getByTestId("assistant-message")).toHaveText(
    "Better luck this time.",
  )
  await expect(page.getByRole("alert")).toHaveCount(0)
  await expect(page.getByTestId("owner-message")).toHaveText([
    `Please answer ${id}`,
  ])
  const sent = await receivedRequests(request, id)
  expect(sent).toHaveLength(2)
  expect(sent[1]).toEqual(sent[0])
})

test("Another tab shows a streaming reply as arriving and can't send into it", async ({
  page,
  request,
}) => {
  const id = marker()
  await scriptReply(request, {
    match: id,
    chunks: ["Slowly ", "but surely."],
    delay_seconds: 4,
  })
  await page.goto("/")
  await send(page, `Take your time ${id}`)
  await expect(page.getByTestId("assistant-message")).toHaveText("Slowly")
  const otherTab = await page.context().newPage()
  await otherTab.goto(page.url())

  await expect(otherTab.getByTestId("assistant-message")).toHaveText("Slowly")
  await expect(otherTab.getByTestId("message-status")).toHaveCount(0)
  await otherTab.getByTestId("composer").fill(`Meanwhile ${id}`)
  await expect(otherTab.getByRole("button", { name: "Send" })).toBeDisabled()

  await expect(otherTab.getByTestId("assistant-message")).toHaveText(
    "Slowly but surely.",
  )
  await expect(otherTab.getByRole("button", { name: "Send" })).toBeEnabled()
})

test("A reply cut off by closing its tab is shown as stopped", async ({
  page,
  request,
}) => {
  const id = marker()
  await scriptReply(request, {
    match: id,
    chunks: ["Cut ", "off."],
    delay_seconds: 30,
  })
  const otherTab = await page.context().newPage()
  await otherTab.goto("/")
  await send(otherTab, `Closing soon ${id}`)
  await expect(otherTab.getByTestId("assistant-message")).toHaveText("Cut")
  await page.goto(otherTab.url())
  await expect(page.getByTestId("assistant-message")).toHaveText("Cut")
  await page.getByTestId("composer").fill(`Meanwhile ${id}`)
  await expect(page.getByRole("button", { name: "Send" })).toBeDisabled()
  await expect(page.getByTestId("message-status")).toHaveCount(0)

  await otherTab.close()

  await expect(page.getByTestId("message-status")).toHaveText("Stopped")
  await expect(page.getByRole("button", { name: "Send" })).toBeEnabled()
  await page.getByTestId("composer").fill("")

  // A later reply streaming in doesn't make the cut-off one look arriving.
  await scriptReply(request, {
    match: `Again ${id}`,
    chunks: ["Again ", "slowly."],
    delay_seconds: 5,
  })
  await send(page, `Again ${id}`)
  await expect(page.getByTestId("assistant-message").last()).toHaveText("Again")
  await expect(page.getByTestId("message-status")).toHaveText("Stopped")
})

test("When the session expires, the owner signs in again and finds their draft", async ({
  page,
  request,
}) => {
  const id = marker()
  await page.goto("/")
  await send(page, `Before expiry ${id}`)
  await expect(page.getByTestId("assistant-message")).toHaveText(
    `You said: Before expiry ${id}`,
  )
  const conversationUrl = page.url()
  // The server no longer accepts the token, as when it has expired.
  await page.evaluate(() => localStorage.setItem("access_token", "expired"))

  await send(page, `After expiry ${id}`)

  await page.waitForURL(/\/login/)
  await page.getByTestId("email-input").fill(firstSuperuser)
  await page.getByTestId("password-input").fill(firstSuperuserPassword)
  await page.getByRole("button", { name: "Log In" }).click()

  await page.waitForURL(conversationUrl)
  await expect(page.getByTestId("composer")).toHaveValue(`After expiry ${id}`)
  await expect(page.getByTestId("owner-message")).toHaveText([
    `Before expiry ${id}`,
  ])
  expect(await receivedRequests(request, `After expiry ${id}`)).toHaveLength(0)
})

test("A draft in a new Conversation survives signing in again", async ({
  page,
}) => {
  const id = marker()
  await page.goto("/")
  await page.evaluate(() => localStorage.setItem("access_token", "expired"))

  await send(page, `Unsent ${id}`)

  await page.waitForURL(/\/login/)
  await page.getByTestId("email-input").fill(firstSuperuser)
  await page.getByTestId("password-input").fill(firstSuperuserPassword)
  await page.getByRole("button", { name: "Log In" }).click()
  await page.waitForURL("/")
  await expect(page.getByTestId("composer")).toHaveValue(`Unsent ${id}`)
  await expect(
    page
      .getByTestId("conversation-list")
      .getByRole("link", { name: `Unsent ${id}` }),
  ).toHaveCount(0)
})

test("A reply whose tab froze is shown as stopped once the tab falls silent", async ({
  page,
  request,
}) => {
  const id = marker()
  await scriptReply(request, {
    match: id,
    chunks: ["Crash ", "landing."],
    delay_seconds: 30,
  })
  const otherTab = await page.context().newPage()
  await otherTab.goto("/")
  await send(otherTab, `Crashing soon ${id}`)
  await expect(otherTab.getByTestId("assistant-message")).toHaveText("Crash")
  await page.goto(otherTab.url())
  await page.getByTestId("composer").fill(`Meanwhile ${id}`)
  await expect(page.getByRole("button", { name: "Send" })).toBeDisabled()

  // The tab freezes (as a crashed one would): it says nothing more, not
  // even that its reply ended.
  await otherTab.evaluate(() => {
    BroadcastChannel.prototype.postMessage = () => {}
  })

  // Still arriving for a moment: the heartbeat is short, but not instant.
  await expect(page.getByTestId("message-status")).toHaveCount(0)
  await expect(page.getByTestId("message-status")).toHaveText("Stopped", {
    timeout: 10_000,
  })
  await expect(page.getByRole("button", { name: "Send" })).toBeEnabled()
})

test("Two tabs streaming into one Conversation both keep their full replies", async ({
  page,
  request,
}) => {
  const id = marker()
  await scriptReply(request, {
    match: `Quick ${id}`,
    chunks: ["Quick one, ", "quick two, ", "quick done."],
    delay_seconds: 0.3,
  })
  // Many small pieces, so the slow tab nearly always has text not yet saved
  // when the quick tab's reply ends.
  const slowChunks = Array.from({ length: 30 }, (_, i) => `s${i} `)
  await scriptReply(request, {
    match: `Slow ${id}`,
    chunks: slowChunks,
    delay_seconds: 0.1,
  })
  // Two tabs that send within the same instant don't hear about each
  // other's reply in time: drop the notes tabs send about their replies.
  await page.context().addInitScript(() => {
    const post = BroadcastChannel.prototype.postMessage
    BroadcastChannel.prototype.postMessage = function (message) {
      if (this.name !== "knowledge-agent:replies") post.call(this, message)
    }
  })
  await page.goto("/")
  await send(page, `Start ${id}`)
  await expect(page.getByTestId("assistant-message")).toHaveText(
    `You said: Start ${id}`,
  )
  const otherTab = await page.context().newPage()
  await otherTab.goto(page.url())
  await expect(otherTab.getByTestId("owner-message")).toHaveCount(1)

  await send(otherTab, `Slow ${id}`)
  await send(page, `Quick ${id}`)

  const replies = [
    `You said: Start ${id}`,
    slowChunks.join("").trim(),
    "Quick one, quick two, quick done.",
  ]
  for (const tab of [page, otherTab]) {
    await expect(tab.getByTestId("assistant-message")).toHaveText(replies, {
      timeout: 10_000,
    })
  }
  await page.reload()
  await expect(page.getByTestId("assistant-message")).toHaveText(replies)
  await expect(page.getByTestId("owner-message")).toHaveText([
    `Start ${id}`,
    `Slow ${id}`,
    `Quick ${id}`,
  ])
  await expect(page.getByTestId("message-status")).toHaveCount(0)
})
