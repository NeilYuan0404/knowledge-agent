import { expect, type Page } from "@playwright/test"

export async function exerciseLiteratureSearch(page: Page) {
  const results = page.getByRole("region", { name: "文献检索结果" })
  async function search(objective: string, query: string) {
    await page.getByLabel("目标类型").selectOption("literature_search")
    await page.getByLabel("本次研究目标").fill(objective)
    await page.getByLabel("公开检索式", { exact: true }).fill(query)
    const submit = page.getByRole("button", { name: "检索 Europe PMC" })
    await expect(submit).toBeDisabled()
    await page
      .getByRole("checkbox", { name: /我确认可以将此公开检索式发送/ })
      .check()
    await submit.click()
  }

  const failed = "TITLE_ABS:synthetic-unavailable-fixture"
  await search("合成文献服务故障情境", failed)
  await expect(
    page.getByText("Europe PMC 暂时无法完成检索。", { exact: true }),
  ).toBeVisible()
  await expect(results.getByText(failed, { exact: false })).toBeVisible()

  const query = "TITLE_ABS:synthetic-access-fixture"
  await search("复核合成来源的正文位置", query)
  const receipt = results.filter({ hasText: query })
  await expect(
    receipt.getByText("研究问题 · 复核合成来源的正文位置"),
  ).toBeVisible()
  await expect(
    receipt.getByRole("heading", { name: "可核对的证据" }),
  ).toBeVisible()
  await expect(
    receipt.getByRole("heading", { name: "推断与不确定性" }),
  ).toBeVisible()
  await expect(receipt.getByText("已查阅全文片段")).toBeVisible()
  await expect(receipt.getByText("来源原文 · Results")).toBeVisible()
  await expect(
    receipt.getByText("当前许可未明确允许保留全文片段。"),
  ).toBeVisible()
  await expect(
    receipt.getByText("无法验证返回的全文与此记录匹配。"),
  ).toBeVisible()
  await expect(
    receipt.getByText("已略过 1 条无效或重复记录。", { exact: false }),
  ).toBeVisible()
  await expect(
    receipt.getByRole("link", { name: "Synthetic licensed body" }),
  ).toHaveAttribute("href", "https://europepmc.org/article/PMC/PMC11481169")
  await expect(
    receipt.getByText("Invented citation without identifier"),
  ).toHaveCount(0)
  await expect(
    receipt.getByText("Restricted text must never be copied into a Project."),
  ).toHaveCount(0)
  await expect(page.getByText("今日剩余 13 次模型调用")).toBeVisible()
}
