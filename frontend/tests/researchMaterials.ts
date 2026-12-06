import { randomUUID } from "node:crypto"
import { type APIRequestContext, expect, type Page } from "@playwright/test"
import { receivedRequests, scriptReply } from "./fakeProvider"

export async function verifyMaterialWorkflow(
  page: Page,
  request: APIRequestContext,
) {
  const excerpt = "合成研究以第 30 天作为随访终点。"
  await page.getByLabel("资料文件").setInputFiles({
    name: "synthetic-protocol.md",
    mimeType: "text/markdown",
    buffer: Buffer.from(excerpt),
  })
  const upload = page.getByRole("button", { name: "上传资料" })
  await expect(upload).toBeDisabled()
  await page.getByLabel("我确认这是允许上传的合成资料").check()
  await upload.click()

  await expect(
    page.getByText("synthetic-protocol.md", { exact: true }),
  ).toBeVisible()
  await page.getByText("synthetic-protocol.md", { exact: true }).click()
  await expect(page.getByText(excerpt, { exact: true })).toBeVisible()
  await expect(page.getByText("本项目暂无模型资料授权。")).toBeVisible()
  await page.getByLabel("选择 lines:1-1").check()
  await page.getByRole("button", { name: "授权所选片段" }).click()

  const objective = `核对已授权的合成终点 ${randomUUID()}`
  const reply = "合成终点的定义已读取。"
  await scriptReply(request, {
    match: objective,
    chunks: ["SCOPE_EXPANSION\n请选择合成终点资料。"],
  })
  await page.getByLabel("本次研究目标").fill(objective)
  await page.getByRole("button", { name: "开始目标" }).click()
  await expect(page.getByText("请选择合成终点资料。")).toBeVisible()
  await scriptReply(request, { match: objective, chunks: [reply] })
  await page.getByLabel("本次目标使用 synthetic-protocol.md").check()
  await page.getByLabel("您的补充或确认").fill("使用我本次所选的合成终点资料。")
  await page.getByRole("button", { name: "确认并继续" }).click()
  await expect(
    page.getByRole("list", { name: "会话消息" }).getByText(reply),
  ).toBeVisible()
  const dispatched = await receivedRequests(request, objective)
  expect(dispatched).toHaveLength(2)
  expect(dispatched[0].at(-1)?.content).not.toContain(excerpt)
  expect(dispatched[1].at(-1)?.content).toContain(excerpt)

  const receipt = page.getByRole("group", { name: "最近发送的资料片段" })
  await expect(receipt).toBeVisible()
  await receipt.locator("summary").first().click()
  await expect(receipt.getByText(excerpt, { exact: true })).toBeVisible()
  await page.getByRole("button", { name: "撤回授权" }).click()
  await expect(page.getByText("授权已撤回", { exact: true })).toBeVisible()
  await expect(
    page.getByLabel("本次目标使用 synthetic-protocol.md"),
  ).toHaveCount(0)
  await page.reload()
  await expect(page.getByText("授权已撤回", { exact: true })).toBeVisible()
  await expect(receipt).toBeVisible()
}
