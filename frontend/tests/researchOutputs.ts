import { randomUUID } from "node:crypto"
import { type APIRequestContext, expect, type Page } from "@playwright/test"
import { scriptReply } from "./fakeProvider"

export async function verifyOutputWorkflow(
  page: Page,
  request: APIRequestContext,
) {
  const editor = page.getByRole("region", { name: "成果编辑器" })
  await expect(editor.getByLabel("成果名称")).toBeVisible()
  await editor.getByLabel("成果名称").fill("合成分析计划")
  await editor.getByLabel("成果类型").selectOption("analysis_plan")
  await editor.getByLabel("成果语言").fill("English")
  await editor.getByRole("button", { name: "创建成果" }).click()
  const text = editor.getByLabel("成果正文")
  await expect(text).toHaveValue("")

  const objective = `Synthetic analysis plan ${randomUUID()}`
  const response = "# Analysis\nCompare the two synthetic groups."
  await scriptReply(request, { match: objective, chunks: [response] })
  await editor.getByLabel("起草要求").fill(objective)
  await editor.getByRole("button", { name: "生成变更提议" }).click()
  await expect(editor.getByText("AI 变更提议", { exact: true })).toBeVisible()
  await expect(text).toHaveValue("")
  await editor.getByRole("button", { name: "比较提议" }).click()
  await expect(editor.getByRole("region", { name: "提议文本" })).toContainText(
    "Compare the two synthetic groups.",
  )
  await editor.getByRole("button", { name: "应用提议" }).click()
  await expect(text).toHaveValue(response)

  const approval = editor.getByLabel("我授权将当前草稿正文发送给模型")
  await approval.check()

  const updated = "# Analysis\nUse the reviewed synthetic cohort."
  const saves = "**/outputs/*/edits"
  const outputReads = /\/outputs(?:\/[0-9a-f-]+)?$/
  const conversationRead = /\/conversations\/[0-9a-f-]+$/
  await page.route(saves, (route) => route.fulfill({ status: 503 }))
  await text.fill(updated)
  await expect(editor.getByRole("status")).toHaveText("草稿尚未保存")

  await page.route(outputReads, (route) => route.fulfill({ status: 503 }))
  await page.bringToFront()
  await page.evaluate(() => window.dispatchEvent(new Event("visibilitychange")))
  await expect(
    editor.getByRole("button", { name: "重新加载成果" }),
  ).toBeVisible()
  await expect(text).toHaveValue(updated)
  await page.unroute(outputReads)
  await editor.getByRole("button", { name: "重新加载成果" }).click()
  await expect(
    editor.getByRole("button", { name: "重新加载成果" }),
  ).toHaveCount(0)

  await page.route(conversationRead, (route) => route.fulfill({ status: 503 }))
  await page.evaluate(() => window.dispatchEvent(new Event("visibilitychange")))
  await expect(page.getByText("暂时无法刷新会话。")).toBeVisible()
  await expect(text).toHaveValue(updated)
  await page.unroute(conversationRead)
  await page.getByRole("button", { name: "重试刷新" }).click()
  await expect(page.getByText("暂时无法刷新会话。")).toHaveCount(0)

  await page.unroute(saves)
  await editor.getByRole("button", { name: "重试保存" }).click()
  await expect(editor.getByRole("status")).toHaveText("草稿已保存")
  await expect(approval).not.toBeChecked()
  await editor.getByLabel("我已审阅此版本").check()
  await editor.getByRole("button", { name: "接受此版本" }).click()
  await expect(editor.getByText("已接受版本 4")).toBeVisible()

  await page.reload()
  await editor.getByLabel("打开成果").selectOption({ label: "合成分析计划" })
  await expect(text).toHaveValue(
    "# Analysis\nUse the reviewed synthetic cohort.",
  )
  await editor.getByRole("button", { name: "查看版本 3" }).click()
  await editor.getByRole("button", { name: "恢复为新草稿" }).click()
  await expect(text).toHaveValue(response)
  await expect(editor.getByText("已接受版本 4")).toBeVisible()
}
