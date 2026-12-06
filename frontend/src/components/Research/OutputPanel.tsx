import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useBlocker } from "@tanstack/react-router"
import { isAxiosError } from "axios"
import { useCallback, useEffect, useRef, useState } from "react"
import Markdown from "react-markdown"
import type { OutputInput, OutputView, RevisionView } from "@/client"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import { randomId } from "@/lib/randomId"
import { researchApi, researchStatus } from "@/lib/researchApi"
import { type DraftContext, OutputDraftForm } from "./OutputDraftForm"
import { researchTextArea } from "./ProjectEditor"

const kindLabels: Record<OutputInput["kind"], string> = {
  protocol: "研究方案",
  analysis_plan: "分析计划",
  r_script: "R 脚本",
}

const revisionLabels: Record<RevisionView["kind"], string> = {
  researcher: "研究者草稿",
  proposal: "AI 变更提议",
  applied: "已应用提议",
  restored: "已恢复草稿",
}

export function outputQueryKey(researcher: string, projectId: string) {
  return ["research", researcher, "outputs", projectId]
}

function changedRevision(error: unknown): RevisionView | undefined {
  if (isAxiosError<{ detail?: { current?: RevisionView } }>(error)) {
    return error.response?.data?.detail?.current
  }
}

function RevisionCitations({ revision }: { revision: RevisionView }) {
  if (
    revision.citations.length === 0 &&
    revision.unresolved_citations.length === 0
  ) {
    return null
  }
  return (
    <details className="rounded-md border px-3 py-2 text-sm">
      <summary className="cursor-pointer">查看引文来源</summary>
      <ul className="mt-2 grid gap-2">
        {revision.citations.map((citation) => (
          <li key={citation.label} className="grid gap-1 wrap-anywhere">
            <span className="font-medium">
              [{citation.label}] {citation.title ?? "来源不可用"}
            </span>
            {citation.available && (
              <>
                <span className="text-xs text-muted-foreground">
                  {citation.locator} · {citation.access_level}
                </span>
                {citation.url && (
                  <a
                    href={citation.url}
                    className="underline"
                    target="_blank"
                    rel="noreferrer"
                  >
                    查看文献
                  </a>
                )}
                {citation.excerpt && (
                  <blockquote className="max-h-40 overflow-auto border-l pl-2 whitespace-pre-wrap text-xs">
                    {citation.excerpt}
                  </blockquote>
                )}
              </>
            )}
          </li>
        ))}
        {revision.unresolved_citations.length > 0 && (
          <li>
            无法解析的引文{" "}
            {revision.unresolved_citations
              .map((label) => `[${label}]`)
              .join("、")}
          </li>
        )}
      </ul>
    </details>
  )
}

function CompareText({
  base,
  proposed,
  baseLabel = "提议基于的版本",
  proposalLabel = "提议文本",
}: {
  base: string
  proposed: string
  baseLabel?: string
  proposalLabel?: string
}) {
  const before = base.split("\n")
  const after = proposed.split("\n")
  const sharedLength = Math.min(before.length, after.length)
  let start = 0
  while (start < sharedLength && before[start] === after[start]) start += 1
  let end = 0
  while (
    end < sharedLength - start &&
    before[before.length - end - 1] === after[after.length - end - 1]
  )
    end += 1

  return (
    <div className="grid gap-2 2xl:grid-cols-2">
      {[
        {
          label: baseLabel,
          lines: before,
          color: "bg-red-100 dark:bg-red-950",
        },
        {
          label: proposalLabel,
          lines: after,
          color: "bg-green-100 dark:bg-green-950",
        },
      ].map(({ label, lines, color }) => (
        <section key={label} aria-label={label} className="min-w-0 space-y-1">
          <h4 className="text-xs font-medium">{label}</h4>
          <pre className="max-h-52 overflow-auto rounded-md bg-muted p-2 text-xs wrap-anywhere whitespace-pre-wrap">
            {lines
              .slice(0, start)
              .concat(start ? [""] : [])
              .join("\n")}
            <mark className={`text-inherit ${color}`}>
              {lines.slice(start, lines.length - end).join("\n")}
            </mark>
            {end > 0 ? `\n${lines.slice(-end).join("\n")}` : ""}
          </pre>
        </section>
      ))}
    </div>
  )
}

function OutputEditor({
  output,
  context,
  onDirty,
}: {
  output: OutputView
  context: DraftContext
  onDirty: (dirty: boolean) => void
}) {
  const { researcher, projectId, onSessionExpired } = context
  const queryClient = useQueryClient()
  const [base, setBase] = useState(output.current)
  const [text, setText] = useState(output.current.content)
  const [conflict, setConflict] = useState<RevisionView>()
  const [saveError, setSaveError] = useState(false)
  const [saving, setSaving] = useState(false)
  const [actionError, setActionError] = useState("")
  const [acting, setActing] = useState(false)
  const [viewed, setViewed] = useState<string>()
  const [reviewed, setReviewed] = useState<string>()
  const attempt = useRef<{ signature: string; id: string }>(null)
  const revisionAction = useRef<{ signature: string; id: string }>(null)
  const dirty = text !== base.content
  const storedCurrent =
    output.current.number > base.number ? output.current : base
  const selected = output.revisions.find((revision) => revision.id === viewed)
  const accepted = output.revisions.find(
    (revision) => revision.id === output.accepted_revision_id,
  )
  const usedProposals = new Set(
    output.revisions
      .filter(({ kind }) => kind === "applied")
      .map(({ source_revision_id }) => source_revision_id),
  )
  const openProposals = output.revisions.filter(
    (revision) =>
      revision.kind === "proposal" && !usedProposals.has(revision.id),
  )
  const switched = storedCurrent.id !== base.id

  useBlocker({
    shouldBlockFn: () => dirty || saving,
    enableBeforeUnload: dirty || saving,
  })

  useEffect(() => {
    onDirty(dirty || saving)
  }, [dirty, saving, onDirty])

  useEffect(() => {
    if (switched && !dirty && !saving && !conflict) {
      setBase(storedCurrent)
      setText(storedCurrent.content)
    }
  }, [conflict, dirty, saving, storedCurrent, switched])

  const save = useCallback(async () => {
    const signature = JSON.stringify([base.id, text])
    if (attempt.current?.signature !== signature) {
      attempt.current = { signature, id: randomId() }
    }
    setSaving(true)
    setSaveError(false)
    try {
      const revision = await researchApi.saveOutputEdit(
        researcher,
        { project_id: projectId, output_id: output.id },
        {
          request_id: attempt.current.id,
          expected_revision: base.id,
          content: text,
        },
      )
      setBase(revision)
      attempt.current = null
      void queryClient.invalidateQueries({
        queryKey: outputQueryKey(researcher, projectId),
      })
    } catch (failure) {
      const current = changedRevision(failure)
      if (researchStatus(failure) === 401) onSessionExpired()
      else if (current) {
        setConflict(current)
        void queryClient.invalidateQueries({
          queryKey: outputQueryKey(researcher, projectId),
        })
      } else setSaveError(true)
    } finally {
      setSaving(false)
    }
  }, [
    base.id,
    onSessionExpired,
    output.id,
    projectId,
    queryClient,
    researcher,
    text,
  ])

  useEffect(() => {
    if (!dirty || saving || acting || conflict || saveError) return
    const timeout = window.setTimeout(() => void save(), 650)
    return () => window.clearTimeout(timeout)
  }, [acting, conflict, dirty, save, saveError, saving])

  const busy = dirty || saving || acting || Boolean(conflict) || switched

  async function changeRevision(
    action: "apply" | "restore" | "review",
    revision: RevisionView,
  ) {
    if (busy) return
    const signature = JSON.stringify([action, base.id, revision.id])
    if (revisionAction.current?.signature !== signature) {
      revisionAction.current = { signature, id: randomId() }
    }
    const body = {
      request_id: revisionAction.current.id,
      expected_revision: base.id,
      revision_id: revision.id,
    }
    const path = { project_id: projectId, output_id: output.id }
    setActing(true)
    setActionError("")
    try {
      const saved = await (action === "apply"
        ? researchApi.applyOutputProposal(researcher, path, body)
        : action === "restore"
          ? researchApi.restoreOutputRevision(researcher, path, body)
          : researchApi.reviewOutput(researcher, path, {
              ...body,
              reviewed: true,
            }))
      setBase(saved)
      setText(saved.content)
      setViewed(undefined)
      setReviewed(undefined)
      revisionAction.current = null
      await queryClient.invalidateQueries({
        queryKey: outputQueryKey(researcher, projectId),
      })
    } catch (failure) {
      if (researchStatus(failure) === 401) onSessionExpired()
      else if (researchStatus(failure) === 409) {
        setActionError("版本已更新，请检查最新草稿或重新生成提议。")
        void queryClient.invalidateQueries({
          queryKey: outputQueryKey(researcher, projectId),
        })
      } else setActionError("未能更新成果版本，请重试。")
    } finally {
      setActing(false)
    }
  }

  return (
    <div className="grid min-w-0 gap-4">
      <div className="grid gap-1">
        <p className="text-sm font-medium">
          {kindLabels[output.kind]} · {output.language}
        </p>
        {output.kind === "r_script" && (
          <p className="text-sm text-muted-foreground">
            R
            草稿供本地执行。将汇总结果上传至项目资料，并在新目标中选择已授权的片段。
          </p>
        )}
        {accepted && <p className="text-sm">已接受版本 {accepted.number}</p>}
      </div>
      <label className="grid gap-1 text-sm font-medium">
        成果正文
        <textarea
          className={`${researchTextArea} min-h-48 font-mono`}
          value={text}
          onChange={(event) => setText(event.target.value)}
          disabled={acting}
          maxLength={50000}
          spellCheck={output.kind !== "r_script"}
        />
      </label>
      <p role="status" className="text-xs text-muted-foreground">
        {conflict
          ? "发现其他编辑"
          : saveError
            ? "草稿尚未保存"
            : saving
              ? "正在保存草稿…"
              : dirty
                ? "等待自动保存…"
                : "草稿已保存"}
      </p>
      {saveError && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => void save()}
          disabled={saving}
        >
          重试保存
        </Button>
      )}
      {conflict && (
        <div className="grid gap-2 rounded-md border p-3">
          <p role="alert" className="text-sm">
            另一个会话已保存新版本。请选择如何处理这里的编辑。
          </p>
          <CompareText
            base={conflict.content}
            proposed={text}
            baseLabel="服务器草稿"
            proposalLabel="您的未保存编辑"
          />
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setBase(conflict)
                setText(conflict.content)
                setConflict(undefined)
              }}
            >
              使用服务器草稿
            </Button>
            <Button
              type="button"
              size="sm"
              onClick={() => {
                setBase(conflict)
                setConflict(undefined)
              }}
            >
              以我的编辑保存新版本
            </Button>
          </div>
        </div>
      )}
      {!dirty && <RevisionCitations revision={base} />}
      {output.kind !== "r_script" && text.trim() && (
        <details className="rounded-md border px-3 py-2 text-sm">
          <summary className="cursor-pointer">预览 Markdown</summary>
          <div className="prose prose-sm dark:prose-invert mt-2 wrap-anywhere">
            <Markdown skipHtml disallowedElements={["img"]}>
              {text}
            </Markdown>
          </div>
        </details>
      )}
      {base.content.trim() && !busy && !base.reviewed_at && (
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={reviewed === base.id}
              onChange={(event) =>
                setReviewed(event.target.checked ? base.id : undefined)
              }
            />
            我已审阅此版本
          </label>
          <Button
            type="button"
            size="sm"
            disabled={reviewed !== base.id}
            onClick={() => void changeRevision("review", base)}
          >
            接受此版本
          </Button>
        </div>
      )}
      {openProposals.length > 0 && (
        <div className="grid gap-2 border-t pt-4">
          <h3 className="text-sm font-semibold">AI 变更提议</h3>
          {openProposals.map((proposal) => (
            <div
              key={proposal.id}
              className="flex flex-wrap items-center justify-between gap-2"
            >
              <span className="text-xs text-muted-foreground">
                版本 {proposal.number}
                {proposal.base_id !== base.id ? " · 基于旧草稿" : ""}
              </span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setViewed(proposal.id)}
              >
                比较提议
              </Button>
            </div>
          ))}
        </div>
      )}
      {selected && (
        <div className="grid gap-2 rounded-md border p-3">
          {selected.kind === "proposal" ? (
            <>
              <CompareText
                base={
                  output.revisions.find(
                    (revision) => revision.id === selected.base_id,
                  )?.content ?? ""
                }
                proposed={selected.content}
              />
              <Button
                type="button"
                size="sm"
                disabled={busy || selected.base_id !== base.id}
                onClick={() => void changeRevision("apply", selected)}
              >
                应用提议
              </Button>
            </>
          ) : (
            <>
              <h3 className="text-sm font-semibold">版本 {selected.number}</h3>
              <pre className="max-h-52 overflow-auto rounded-md bg-muted p-2 text-xs wrap-anywhere whitespace-pre-wrap">
                {selected.content}
              </pre>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={busy || selected.id === base.id}
                onClick={() => void changeRevision("restore", selected)}
              >
                恢复为新草稿
              </Button>
            </>
          )}
          <RevisionCitations revision={selected} />
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setViewed(undefined)}
          >
            关闭版本详情
          </Button>
        </div>
      )}
      {actionError && (
        <p role="alert" className="text-sm text-destructive">
          {actionError}
        </p>
      )}
      <details className="group" open>
        <summary className="cursor-pointer text-sm font-medium">
          版本历史
        </summary>
        <ul className="mt-2 grid max-h-44 gap-1 overflow-auto">
          {output.revisions
            .filter(({ kind }) => kind !== "proposal")
            .map((revision) => (
              <li
                key={revision.id}
                className="flex items-center justify-between gap-2 text-xs"
              >
                <span>
                  {revisionLabels[revision.kind]}
                  {revision.id === base.id ? " · 当前" : ""}
                </span>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => setViewed(revision.id)}
                >
                  查看版本 {revision.number}
                </Button>
              </li>
            ))}
        </ul>
      </details>
      <OutputDraftForm
        output={{ ...output, current: base }}
        disabled={busy}
        context={context}
      />
    </div>
  )
}

export function OutputPanel(context: DraftContext) {
  const { researcher, projectId, onSessionExpired } = context
  const queryClient = useQueryClient()
  const key = outputQueryKey(researcher, projectId)
  const [selected, setSelected] = useState("")
  const [dirty, setDirty] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const createAttempt = useRef<{ signature: string; id: string }>(null)
  const list = useQuery({
    queryKey: key,
    retry: false,
    queryFn: ({ signal }) => researchApi.outputs(researcher, projectId, signal),
  })
  const detailKey = [...key, selected]
  const detail = useQuery({
    queryKey: detailKey,
    enabled: Boolean(selected),
    retry: false,
    queryFn: ({ signal }) =>
      researchApi.output(
        researcher,
        { project_id: projectId, output_id: selected },
        signal,
      ),
  })

  useEffect(() => {
    if (
      researchStatus(list.error) === 401 ||
      researchStatus(detail.error) === 401
    )
      onSessionExpired()
  }, [detail.error, list.error, onSessionExpired])

  async function create(data: FormData) {
    const kind = data.get("kind")
    if (kind !== "protocol" && kind !== "analysis_plan" && kind !== "r_script")
      return
    const fields = {
      kind,
      title: String(data.get("title")).trim(),
      language: String(data.get("language")).trim(),
    }
    if (!fields.title || !fields.language) return
    const signature = JSON.stringify(fields)
    if (createAttempt.current?.signature !== signature) {
      createAttempt.current = { signature, id: randomId() }
    }
    setPending(true)
    setError("")
    try {
      const output = await researchApi.createOutput(researcher, projectId, {
        ...fields,
        kind,
        request_id: createAttempt.current.id,
      })
      queryClient.setQueryData([...key, output.id], output)
      await queryClient.invalidateQueries({ queryKey: key })
      setSelected(output.id)
      createAttempt.current = null
    } catch (failure) {
      if (researchStatus(failure) === 401) onSessionExpired()
      else setError("未能创建成果，请重试。")
    } finally {
      setPending(false)
    }
  }

  return (
    <section
      aria-labelledby="output-editor-title"
      className="grid min-w-0 content-start gap-4 rounded-xl border bg-background p-4"
    >
      <h2 id="output-editor-title" className="text-base font-semibold">
        成果编辑器
      </h2>
      {list.isPending && (
        <p className="text-sm text-muted-foreground">正在读取成果…</p>
      )}
      {list.error || detail.error ? (
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => (list.error ? list.refetch() : detail.refetch())}
        >
          重新加载成果
        </Button>
      ) : (
        list.data && (
          <>
            <label className="grid gap-1 text-sm font-medium">
              打开成果
              <select
                className="rounded-md border bg-background px-2 py-1"
                value={selected}
                onChange={(event) => setSelected(event.target.value)}
                disabled={dirty || pending}
              >
                <option value="">新建成果</option>
                {list.data.map((output) => (
                  <option key={output.id} value={output.id}>
                    {output.title}
                  </option>
                ))}
              </select>
            </label>
            {selected ? (
              detail.data ? (
                <OutputEditor
                  key={selected}
                  output={detail.data}
                  context={context}
                  onDirty={setDirty}
                />
              ) : (
                <p className="text-sm text-muted-foreground">正在打开成果…</p>
              )
            ) : (
              <form
                className="grid gap-3"
                onSubmit={(event) => {
                  event.preventDefault()
                  void create(new FormData(event.currentTarget))
                }}
              >
                <label
                  className="grid gap-1 text-sm font-medium"
                  htmlFor="output-title"
                >
                  成果名称
                  <Input
                    id="output-title"
                    name="title"
                    maxLength={160}
                    required
                    disabled={pending}
                  />
                </label>
                <label className="grid gap-1 text-sm font-medium">
                  成果类型
                  <select
                    className="rounded-md border bg-background px-2 py-1"
                    name="kind"
                    disabled={pending}
                  >
                    {Object.entries(kindLabels).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label
                  className="grid gap-1 text-sm font-medium"
                  htmlFor="output-language"
                >
                  成果语言
                  <Input
                    id="output-language"
                    name="language"
                    defaultValue="中文"
                    maxLength={80}
                    required
                    disabled={pending}
                  />
                </label>
                <LoadingButton
                  type="submit"
                  loading={pending}
                  className="justify-self-start"
                >
                  创建成果
                </LoadingButton>
              </form>
            )}
          </>
        )
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </section>
  )
}
