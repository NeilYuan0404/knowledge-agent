import { expect, type Page, test } from "@playwright/test"
import { scriptReply } from "./fakeProvider.ts"
import { randomEmail } from "./utils/random.ts"

/** A unique marker, so parallel tests never share fake-provider scripts. */
const marker = () => randomEmail().split("@")[0]

async function send(page: Page, text: string) {
  const composer = page.getByTestId("composer")
  await composer.fill(text)
  await composer.press("Enter")
  await expect(page.getByTestId("assistant-message").last()).toHaveText(
    `You said: ${text}`,
  )
  // The reply ends after its text: the server records usage before its final
  // event, and until then Enter sends nothing. Send comes back once it ends.
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible()
}

test("Conversations and their Messages survive a reload", async ({ page }) => {
  const id = marker()
  await page.goto("/")
  await send(page, `First question ${id}`)
  await send(page, `Second question ${id}`)

  await page.reload()

  await expect(page.getByTestId("owner-message")).toHaveText([
    `First question ${id}`,
    `Second question ${id}`,
  ])
  await expect(page.getByTestId("assistant-message")).toHaveText([
    `You said: First question ${id}`,
    `You said: Second question ${id}`,
  ])
})

test("Switching between Conversations shows each one's Messages", async ({
  page,
}) => {
  const id = marker()
  await page.goto("/")
  await send(page, `About Rust ${id}`)
  await page.getByRole("link", { name: "New Conversation" }).click()
  await expect(page.getByTestId("owner-message")).toHaveCount(0)
  await send(page, `About Go ${id}`)
  const list = page.getByTestId("conversation-list")

  await list.getByRole("link", { name: `About Rust ${id}` }).click()
  await expect(page.getByTestId("owner-message")).toHaveText([
    `About Rust ${id}`,
  ])

  await list.getByRole("link", { name: `About Go ${id}` }).click()
  await expect(page.getByTestId("owner-message")).toHaveText([`About Go ${id}`])
})

const conversationLinks = (page: Page) =>
  page.getByTestId("conversation-list").getByRole("link")

async function openActions(page: Page, title: string) {
  const link = page.getByTestId("conversation-list").getByRole("link", {
    name: title,
  })
  await link.hover()
  await page.getByRole("button", { name: `Actions for ${title}` }).click()
}

test("A new Conversation is titled from its first Message and can be renamed", async ({
  page,
}) => {
  const id = marker()
  await page.goto("/")
  await send(page, `How does epoll work? ${id}\nI mean on Linux.`)
  await send(page, `And kqueue? ${id}`)
  await expect(conversationLinks(page)).toHaveText([
    `How does epoll work? ${id}`,
  ])

  await openActions(page, `How does epoll work? ${id}`)
  await page.getByRole("menuitem", { name: "Rename" }).click()
  await page.getByRole("textbox", { name: "Title" }).fill(`epoll notes ${id}`)
  await page.getByRole("button", { name: "Rename" }).click()

  await expect(conversationLinks(page)).toHaveText([`epoll notes ${id}`])
  await page.reload()
  await expect(conversationLinks(page)).toHaveText([`epoll notes ${id}`])
})

test("Deleting a Conversation asks first, then removes it for good", async ({
  page,
}) => {
  const id = marker()
  await page.goto("/")
  await send(page, `Keep me ${id}`)
  await page.getByRole("link", { name: "New Conversation" }).click()
  await send(page, `Delete me ${id}`)

  await openActions(page, `Delete me ${id}`)
  await page.getByRole("menuitem", { name: "Delete" }).click()
  await expect(page.getByRole("dialog")).toContainText("can't be undone")
  await page.getByRole("button", { name: "Cancel" }).click()
  await expect(conversationLinks(page)).toHaveCount(2)

  await openActions(page, `Delete me ${id}`)
  await page.getByRole("menuitem", { name: "Delete" }).click()
  await page.getByRole("button", { name: "Delete" }).click()

  await expect(conversationLinks(page)).toHaveText([`Keep me ${id}`])
  await expect(page.getByTestId("owner-message")).toHaveCount(0)
  await page.reload()
  await expect(conversationLinks(page)).toHaveText([`Keep me ${id}`])
})

test("The list shows the most recently active Conversation first", async ({
  page,
}) => {
  const id = marker()
  await page.goto("/")
  await send(page, `Older ${id}`)
  await page.getByRole("link", { name: "New Conversation" }).click()
  await send(page, `Newer ${id}`)
  await expect(conversationLinks(page)).toHaveText([
    `Newer ${id}`,
    `Older ${id}`,
  ])

  await conversationLinks(page)
    .filter({ hasText: `Older ${id}` })
    .click()
  await send(page, `Back to the older one ${id}`)

  await expect(conversationLinks(page)).toHaveText([
    `Older ${id}`,
    `Newer ${id}`,
  ])
})

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test("Conversations are reached through a drawer", async ({ page }) => {
    const id = marker()
    await page.goto("/")
    await send(page, `First ${id}`)
    await page.getByRole("button", { name: "Open Sidebar" }).click()
    await page.getByRole("link", { name: "New Conversation" }).click()
    await send(page, `Second ${id}`)

    await page.getByRole("button", { name: "Open Sidebar" }).click()
    await conversationLinks(page)
      .filter({ hasText: `First ${id}` })
      .click()

    await expect(page.getByTestId("conversation-list")).toBeHidden()
    await expect(page.getByTestId("owner-message")).toHaveText([`First ${id}`])
  })
})

test("The owner is told Conversations live only in this browser", async ({
  page,
}) => {
  await page.goto("/")

  await expect(page.getByTestId("storage-notice")).toContainText(
    "only in this browser",
  )
  await expect(page.getByTestId("storage-warning")).toBeHidden()
})

test("Without browser storage, chat still works and a warning is shown", async ({
  page,
}) => {
  await page.addInitScript(() => {
    window.indexedDB.open = () => {
      throw new DOMException("Storage is disabled", "InvalidStateError")
    }
  })
  const id = marker()
  await page.goto("/")

  await expect(page.getByTestId("storage-warning")).toBeVisible()
  await send(page, `Still works ${id}`)
  await expect(conversationLinks(page)).toHaveText([`Still works ${id}`])
})

test("Only the Messages themselves are sent to the server", async ({
  page,
}) => {
  const id = marker()
  const bodies: unknown[] = []
  page.on("request", (request) => {
    if (request.url().includes("/api/") && request.method() !== "GET") {
      bodies.push(request.postDataJSON())
    }
  })
  await page.goto("/")
  await send(page, `Private one ${id}`)
  await openActions(page, `Private one ${id}`)
  await page.getByRole("menuitem", { name: "Rename" }).click()
  await page.getByRole("textbox", { name: "Title" }).fill(`Secret ${id}`)
  await page.getByRole("button", { name: "Rename" }).click()
  await send(page, `Private two ${id}`)

  expect(bodies).toEqual([
    { messages: [{ author: "owner", content: `Private one ${id}` }] },
    {
      messages: [
        { author: "owner", content: `Private one ${id}` },
        { author: "assistant", content: `You said: Private one ${id}` },
        { author: "owner", content: `Private two ${id}` },
      ],
    },
  ])
})

test("Changes made in another tab show up without being overwritten", async ({
  page,
  context,
}) => {
  const id = marker()
  await page.goto("/")
  await send(page, `Shared ${id}`)
  const otherTab = await context.newPage()
  await otherTab.goto("/")

  await openActions(otherTab, `Shared ${id}`)
  await otherTab.getByRole("menuitem", { name: "Rename" }).click()
  await otherTab.getByRole("textbox", { name: "Title" }).fill(`Renamed ${id}`)
  await otherTab.getByRole("button", { name: "Rename" }).click()
  await expect(conversationLinks(page)).toHaveText([`Renamed ${id}`])

  await send(page, `Follow-up ${id}`)
  await page.reload()
  await expect(conversationLinks(page)).toHaveText([`Renamed ${id}`])
  await expect(page.getByTestId("owner-message")).toHaveText([
    `Shared ${id}`,
    `Follow-up ${id}`,
  ])
})

test.describe("while a reply streams in one tab", () => {
  const slowReply = (id: string) => ({
    match: `Slow ${id}`,
    chunks: ["One, ", "two, ", "three, ", "four."],
    delay_seconds: 1,
  })

  test("a rename in another tab is kept", async ({
    page,
    context,
    request,
  }) => {
    const id = marker()
    await scriptReply(request, slowReply(id))
    await page.goto("/")
    await send(page, `Shared ${id}`)
    const otherTab = await context.newPage()
    await otherTab.goto("/")

    await page.getByTestId("composer").fill(`Slow ${id}`)
    await page.getByTestId("composer").press("Enter")
    await expect(page.getByTestId("assistant-message").last()).toContainText(
      "One,",
    )
    await openActions(otherTab, `Shared ${id}`)
    await otherTab.getByRole("menuitem", { name: "Rename" }).click()
    await otherTab.getByRole("textbox", { name: "Title" }).fill(`Renamed ${id}`)
    await otherTab.getByRole("button", { name: "Rename" }).click()
    await expect(page.getByTestId("assistant-message").last()).toHaveText(
      "One, two, three, four.",
    )

    for (const tab of [page, otherTab]) {
      await tab.reload()
      await expect(conversationLinks(tab)).toHaveText([`Renamed ${id}`])
    }
    await expect(page.getByTestId("assistant-message").last()).toHaveText(
      "One, two, three, four.",
    )
  })

  test("a delete in another tab is final", async ({
    page,
    context,
    request,
  }) => {
    const id = marker()
    await scriptReply(request, slowReply(id))
    await page.goto("/")
    await send(page, `Doomed ${id}`)
    const otherTab = await context.newPage()
    await otherTab.goto("/")

    await page.getByTestId("composer").fill(`Slow ${id}`)
    await page.getByTestId("composer").press("Enter")
    await expect(page.getByTestId("assistant-message").last()).toContainText(
      "One,",
    )
    await openActions(otherTab, `Doomed ${id}`)
    await otherTab.getByRole("menuitem", { name: "Delete" }).click()
    await otherTab.getByRole("button", { name: "Delete" }).click()

    await expect(conversationLinks(page)).toHaveCount(0)
    // Long enough for the rest of the reply to have arrived, had it not stopped.
    await page.waitForTimeout(4000)
    for (const tab of [page, otherTab]) {
      await tab.reload()
      await expect(tab.getByTestId("composer")).toBeVisible()
      await expect(conversationLinks(tab)).toHaveCount(0)
    }
  })
})

test("A reply cut off without the server saying why is shown as failed", async ({
  page,
}) => {
  const id = marker()
  await page.route("**/api/v1/chat/", (route) =>
    route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body: 'event: delta\ndata: {"text": "Half a rep"}\n\n',
    }),
  )
  await page.goto("/")

  await page.getByTestId("composer").fill(`Cut off ${id}`)
  await page.getByTestId("composer").press("Enter")

  await expect(page.getByRole("alert")).toContainText(
    "Could not get a reply from the server.",
  )
  await expect(page.getByTestId("assistant-message")).toHaveText("Half a rep")
})
