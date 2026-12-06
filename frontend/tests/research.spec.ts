import { execFileSync } from "node:child_process"
import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"
import { receivedRequests, scriptReply } from "./fakeProvider"
import { exerciseLiteratureSearch } from "./researchLiterature"
import { verifyMaterialWorkflow } from "./researchMaterials"
import { verifyOutputWorkflow } from "./researchOutputs"

const password = "Synthetic study password 28!"

function invite(slot: "A" | "B") {
  const token = process.env[`RESEARCH_TEST_INVITE_${slot}`]
  const email = process.env[`RESEARCH_TEST_EMAIL_${slot}`]
  if (token && email) return { email, token }
  if (process.env.PLAYWRIGHT_BASE_URL) {
    throw new Error(
      "Supply two synthetic Researcher email and invitation pairs for the running backend",
    )
  }
  const localEmail = `research-${randomUUID()}@example.com`
  const localToken = execFileSync(
    "uv",
    ["run", "python", "-m", "app.research.operator_cli", "invite", localEmail],
    { cwd: new URL("../../backend", import.meta.url), encoding: "utf8" },
  ).trim()
  return { email: localEmail, token: localToken }
}

async function signIn(page: Page, email: string) {
  await page.getByLabel("邮箱").fill(email)
  await page.getByLabel("密码", { exact: true }).fill(password)
  await page.getByRole("button", { name: "登录", exact: true }).click()
  await expect(page.getByRole("button", { name: "退出登录" })).toBeVisible()
}

async function enroll(page: Page, researcher: ReturnType<typeof invite>) {
  await page.goto(`/workspace#invite=${researcher.token}`)
  await expect(page.getByLabel("设置密码")).toBeVisible()
  await expect.poll(() => new URL(page.url()).hash).toBe("")
  await page.getByLabel("设置密码").fill(password)
  await page.getByRole("button", { name: "领取邀请" }).click()
  await signIn(page, researcher.email)
}

function conversationMessage(page: Page, content: string) {
  return page.getByRole("list", { name: "会话消息" }).getByText(content)
}

async function createProject(page: Page, title: string, question: string) {
  await page.getByRole("button", { name: "新建项目" }).click()
  await page.getByLabel("项目名称").fill(title)
  await page.getByLabel("研究问题或当前障碍").fill(question)
  await page.getByRole("button", { name: "创建项目" }).click()
  await expect(page.getByRole("heading", { name: title })).toBeVisible()
  await expect(conversationMessage(page, question)).toBeVisible()
}

async function reviewProjectMemory(page: Page) {
  const memory = page.getByRole("region", { name: "项目记忆" })
  await expect(memory.getByText("暂无已确认记录")).toBeVisible()
  await expect(memory.getByText("暂无待确认提议")).toBeVisible()
  await memory.getByLabel("来源消息").selectOption({ index: 1 })
  for (const [kind, statement] of [
    ["key_parameter", "随访八周"],
    ["protocol_change", "第八周复核模拟终点"],
    ["task_completion", "已复核模拟数据字典"],
    ["open_question", "如何记录未完成的访问？"],
  ]) {
    await memory.getByLabel("记录类型").selectOption(kind)
    await memory.getByLabel("内容").fill(statement)
    await memory
      .getByRole("button", {
        name: kind === "open_question" ? "保存待解问题" : "保存待确认提议",
      })
      .click()
    await expect(memory.getByText(statement, { exact: true })).toBeVisible()
  }
  const proposed = memory.getByRole("region", { name: "待确认提议" })
  await expect(
    proposed.getByRole("link", { name: "原始消息" }).first(),
  ).toHaveAttribute("href", /#research-message-\d+$/)
  await proposed.getByRole("checkbox", { name: "随访八周" }).check()
  await proposed.getByRole("checkbox", { name: "第八周复核模拟终点" }).check()
  await expect(memory.getByText("暂无已确认记录")).toBeVisible()
  await proposed.getByRole("button", { name: "确认所选提议（2）" }).click()
  const confirmed = memory.getByRole("region", { name: "已确认记录" })
  await expect(confirmed.getByText("随访八周")).toBeVisible()
  await expect(confirmed.getByText("第八周复核模拟终点")).toBeVisible()
  await expect(
    proposed.getByRole("checkbox", { name: "已复核模拟数据字典" }),
  ).toBeVisible()
  await expect(confirmed.getByText("已复核模拟数据字典")).toHaveCount(0)
  await proposed.getByRole("checkbox", { name: "已复核模拟数据字典" }).check()
  await proposed.getByRole("button", { name: "确认所选提议（1）" }).click()
  await expect(confirmed.getByText("已复核模拟数据字典")).toBeVisible()
  await expect(proposed.getByRole("checkbox")).toHaveCount(0)
  await expect(
    memory
      .getByRole("region", { name: "待解问题" })
      .getByText("如何记录未完成的访问？"),
  ).toBeVisible()
}

test("two invited Researchers switch private Projects and reopen a saved Conversation in a fresh browser", async ({
  browser,
  baseURL,
  request,
}) => {
  test.setTimeout(60_000)
  const a = invite("A")
  const b = invite("B")
  const first = await browser.newContext({ baseURL, storageState: undefined })
  const second = await browser.newContext({ baseURL, storageState: undefined })
  const fresh = await browser.newContext({ baseURL, storageState: undefined })
  const freshOther = await browser.newContext({
    baseURL,
    storageState: undefined,
  })
  try {
    const owner = await first.newPage()
    await owner.goto("/workspace")
    await expect(
      owner.getByRole("heading", { name: "登录 Research OS" }),
    ).toBeVisible()
    await enroll(owner, a)
    await createProject(owner, "合成研究甲", "如何定义模拟数据的主要终点？")
    const savedUrl = owner.url()
    await owner.getByLabel("记录研究进展").fill("已记录合成研究的第一个问题。")
    await owner.getByRole("button", { name: "保存消息" }).click()
    await expect(
      conversationMessage(owner, "已记录合成研究的第一个问题。"),
    ).toBeVisible()

    const objective = `复核合成研究的终点 ${randomUUID()}`
    const reply = "请在比较前写出合成终点的定义。"
    // The fake provider reports usage even though it sends no reply text.
    await scriptReply(request, { match: objective, chunks: [] })
    await owner.getByLabel("本次研究目标").fill(objective)
    await owner.getByRole("button", { name: "开始目标" }).click()
    await expect(owner.getByText("模型服务暂时无法完成这一步。")).toBeVisible()
    await expect(owner.getByText("今日剩余 14 次模型调用")).toBeVisible()
    await expect(
      owner.getByText("59,985 tokens", { exact: false }),
    ).toBeVisible()
    await owner
      .getByLabel("记录研究进展")
      .fill("模型暂不可用时记录的研究进展。")
    await owner.getByRole("button", { name: "保存消息" }).click()
    await expect(
      conversationMessage(owner, "模型暂不可用时记录的研究进展。"),
    ).toBeVisible()
    await scriptReply(request, { match: objective, chunks: [reply] })
    await owner.getByRole("button", { name: "重试目标" }).click()
    await expect(owner.getByText("目标已完成", { exact: true })).toBeVisible()
    await expect(
      owner.getByRole("list", { name: "会话消息" }).getByText(reply),
    ).toBeVisible()
    expect(await receivedRequests(request, objective)).toHaveLength(2)
    await reviewProjectMemory(owner)
    await exerciseLiteratureSearch(owner)

    await createProject(owner, "合成研究乙", "还缺少哪些模拟变量？")
    await owner.getByRole("link", { name: "合成研究甲" }).click()
    await expect(
      conversationMessage(owner, "已记录合成研究的第一个问题。"),
    ).toBeVisible()
    await expect(
      conversationMessage(owner, "还缺少哪些模拟变量？"),
    ).toHaveCount(0)

    const other = await second.newPage()
    await enroll(other, b)
    await createProject(other, "合成研究丙", "如何复核模拟结果？")
    await createProject(other, "合成研究丁", "哪个模拟变量需要检查？")
    await other.getByRole("link", { name: "合成研究丙" }).click()
    await expect(conversationMessage(other, "如何复核模拟结果？")).toBeVisible()
    const otherUrl = other.url()
    await other.getByLabel("记录研究进展").fill("已复核第一份模拟结果。")
    await other.getByRole("button", { name: "保存消息" }).click()
    await expect(
      conversationMessage(other, "已复核第一份模拟结果。"),
    ).toBeVisible()
    await expect(other.getByRole("link", { name: "合成研究甲" })).toHaveCount(0)
    await other.goto(savedUrl)
    await expect(other.getByRole("alert")).toHaveText("无法打开此会话。")
    await expect(
      conversationMessage(other, "已记录合成研究的第一个问题。"),
    ).toHaveCount(0)

    const reopened = await fresh.newPage()
    await reopened.goto(savedUrl)
    await expect(
      reopened.getByRole("heading", { name: "登录 Research OS" }),
    ).toBeVisible()
    await signIn(reopened, a.email)
    await expect(
      reopened.getByRole("heading", { name: "合成研究甲" }),
    ).toBeVisible()
    await expect(
      conversationMessage(reopened, "如何定义模拟数据的主要终点？"),
    ).toBeVisible()
    await expect(
      conversationMessage(reopened, "已记录合成研究的第一个问题。"),
    ).toBeVisible()
    await expect(
      reopened.getByText("目标已完成", { exact: true }),
    ).toBeVisible()
    await expect(
      reopened.getByRole("list", { name: "会话消息" }).getByText(reply),
    ).toBeVisible()
    await expect(
      reopened
        .getByRole("region", { name: "已确认记录" })
        .getByText("随访八周"),
    ).toBeVisible()
    const otherReopened = await freshOther.newPage()
    await otherReopened.goto(otherUrl)
    await signIn(otherReopened, b.email)
    await expect(
      otherReopened.getByRole("heading", { name: "合成研究丙" }),
    ).toBeVisible()
    await verifyMaterialWorkflow(reopened, request)
    await verifyOutputWorkflow(reopened, request)
    await expect(
      conversationMessage(otherReopened, "已复核第一份模拟结果。"),
    ).toBeVisible()
  } finally {
    await Promise.all([
      first.close(),
      second.close(),
      fresh.close(),
      freshOther.close(),
    ])
  }
})
