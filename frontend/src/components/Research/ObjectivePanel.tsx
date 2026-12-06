import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useRef, useState } from "react"
import type { GrantView, ObjectiveView, ObjectiveWorkspaceView } from "@/client"
import { Button } from "@/components/ui/button"
import { LoadingButton } from "@/components/ui/loading-button"
import { literatureQueryKey } from "@/lib/literatureSources"
import { randomId } from "@/lib/randomId"
import {
  objectiveQueryKey,
  researchApi,
  researchStatus,
} from "@/lib/researchApi"
import { outputQueryKey } from "./OutputPanel"
import { researchTextArea } from "./ProjectEditor"

const statusText: Record<string, string> = {
  queued: "目标已排队",
  running: "目标执行中",
  waiting_for_input: "等待您的输入",
  completed: "目标已完成",
  stopped: "目标已停止",
  failed: "目标未完成",
}

const failureText: Record<string, string> = {
  quota_exhausted: "今日模型用量已用完。",
  rate_limited: "模型服务达到频率限制。",
  provider_busy: "模型正在处理另一项请求，请稍后重试。",
  provider_unavailable: "当前配置没有可用的模型服务。",
  provider_failure: "模型服务暂时无法完成这一步。",
  interrupted: "执行已中断，已保存的进展可以继续使用。",
  read_failed: "暂时无法读取此步骤所需的资料。",
  consequential_choice: "继续前请确认需要您决定的事项。",
  missing_information: "继续前需要补充关键信息。",
  scope_expansion: "继续前请确认是否扩大本次目标的范围。",
}

function dateLabel(value: string) {
  return new Date(value).toLocaleString()
}

function isRunning(status?: string) {
  return status === "queued" || status === "running"
}

export function ObjectivePanel({
  researcher,
  projectId,
  conversationId,
  onSessionExpired,
  materialSelections,
  onMaterialsUsed,
}: {
  researcher: string
  projectId: string
  conversationId: string
  onSessionExpired: () => void
  materialSelections: GrantView[]
  onMaterialsUsed: () => void
}) {
  const queryClient = useQueryClient()
  const key = objectiveQueryKey(researcher, projectId, conversationId)
  const path = { project_id: projectId, conversation_id: conversationId }
  const query = useQuery({
    queryKey: key,
    retry: false,
    gcTime: 0,
    queryFn: ({ signal }) =>
      researchApi.objectiveWorkspace(researcher, path, signal),
    refetchInterval: (current) =>
      isRunning(current.state.data?.latest?.status) ? 500 : 10000,
  })
  const [content, setContent] = useState("")
  const [kind, setKind] = useState<"discussion" | "literature_search">(
    "discussion",
  )
  const [publicQuery, setPublicQuery] = useState("")
  const [approved, setApproved] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const attempt = useRef<{ action: string; requestId: string }>(null)
  const latest = query.data?.latest
  const active = isRunning(latest?.status)
  const waiting = latest?.status === "waiting_for_input"
  const canResume = waiting && latest.kind === "discussion"
  const isLiterature = !waiting && kind === "literature_search"
  const canSubmit = Boolean(
    content.trim() &&
      (isLiterature
        ? approved && publicQuery.trim()
        : materialSelections.length <= 6),
  )

  useEffect(() => {
    if (researchStatus(query.error) === 401) onSessionExpired()
  }, [query.error, onSessionExpired])

  useEffect(() => {
    if (!latest?.id) return
    void queryClient.invalidateQueries({
      queryKey: ["research", researcher, "material-context", projectId],
    })
    void queryClient.invalidateQueries({
      queryKey: ["research", researcher, "material-grants", projectId],
    })
    if (latest.status === "completed" || latest.status === "failed") {
      void queryClient.invalidateQueries({
        queryKey: [
          "research",
          researcher,
          "conversation",
          projectId,
          conversationId,
        ],
      })
      if (latest.kind === "draft_output") {
        void queryClient.invalidateQueries({
          queryKey: outputQueryKey(researcher, projectId),
        })
      }
      if (latest.kind === "literature_search") {
        void queryClient.invalidateQueries({
          queryKey: literatureQueryKey(researcher, projectId),
        })
      }
    }
  }, [
    latest?.id,
    latest?.kind,
    latest?.status,
    queryClient,
    researcher,
    projectId,
    conversationId,
  ])

  async function submit(action: "start" | "retry" | "resume" | "stop") {
    const text = content.trim()
    const discussionOptions = {
      material_selections: materialSelections.map(
        ({ origin_project_id, material_id, locators }) => ({
          origin_project_id,
          material_id,
          locators,
        }),
      ),
    }
    const startOptions = isLiterature
      ? { public_query: publicQuery.trim(), approved_public_query: approved }
      : discussionOptions
    const signature = JSON.stringify([
      action,
      latest?.id,
      action === "start" || action === "resume" ? text : null,
      action === "start" ? kind : null,
      action === "start" ? startOptions : null,
      action === "resume" ? discussionOptions : null,
    ])
    if (attempt.current?.action !== signature) {
      attempt.current = { action: signature, requestId: randomId() }
    }
    const request_id = attempt.current.requestId
    setPending(true)
    setError("")
    try {
      let result: ObjectiveView
      if (action === "start") {
        result = await researchApi.startObjective(researcher, path, {
          request_id,
          content: text,
          kind,
          options: startOptions,
        })
      } else {
        if (!latest) return
        const objectivePath = { ...path, objective_id: latest.id }
        if (action === "retry") {
          result = await researchApi.retryObjective(researcher, objectivePath, {
            request_id,
          })
        } else if (action === "resume") {
          result = await researchApi.resumeObjective(
            researcher,
            objectivePath,
            {
              request_id,
              content: text,
              options: discussionOptions,
            },
          )
        } else {
          result = await researchApi.stopObjective(researcher, objectivePath)
        }
      }
      if (action === "start" || action === "resume") setContent("")
      if ((action === "start" && !isLiterature) || action === "resume") {
        onMaterialsUsed()
      }
      if (action === "start" && isLiterature) {
        setPublicQuery("")
        setApproved(false)
        setKind("discussion")
      }
      attempt.current = null
      await queryClient.cancelQueries({ queryKey: key })
      queryClient.setQueryData<ObjectiveWorkspaceView>(key, {
        latest: result,
        usage: result.usage,
      })
      void queryClient.invalidateQueries({ queryKey: key })
      void queryClient.invalidateQueries({
        queryKey: [
          "research",
          researcher,
          "conversation",
          projectId,
          conversationId,
        ],
      })
    } catch (failure) {
      if (researchStatus(failure) === 401) onSessionExpired()
      else if (researchStatus(failure) === 409) {
        setError("目标状态已变化，请查看最新进度。")
        void queryClient.invalidateQueries({ queryKey: key })
      } else setError("暂时无法更新目标，请重试。")
    } finally {
      setPending(false)
    }
  }

  return (
    <section
      className="grid gap-3 rounded-xl border bg-muted/20 px-5 py-4"
      aria-labelledby="objective-title"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="objective-title" className="text-base font-semibold">
          研究目标
        </h2>
        {query.data && (
          <p className="text-xs text-muted-foreground">
            今日剩余 {query.data.usage.remaining_attempts} 次模型调用
            <span className="ml-2">
              · {query.data.usage.remaining_tokens.toLocaleString()} tokens
            </span>
          </p>
        )}
      </div>
      {query.isPending && (
        <p role="status" className="text-sm">
          正在读取目标进度…
        </p>
      )}
      {query.error && (
        <p role="alert" className="text-sm text-destructive">
          暂时无法读取目标进度。
        </p>
      )}
      {latest && (
        <div className="grid gap-2">
          <p role="status" className="text-sm font-medium">
            {statusText[latest.status]}
          </p>
          <ol
            aria-label="目标进度"
            className="grid list-disc gap-1 pl-5 text-sm text-muted-foreground"
          >
            {latest.events.map((event) => {
              let detail: string | null = null
              if (event.kind === "dispatching") detail = "已发起模型请求"
              if (event.kind === "reading") detail = "正在读取资料"
              if (event.kind === "step_completed") {
                if (event.step === "prepare") detail = "已保存目标"
                else if (event.step === "respond") detail = "已保存模型回复"
                else detail = event.detail || event.step
              }
              if (event.kind === "waiting_for_input") detail = event.detail
              if (!detail) return null
              return (
                <li
                  key={event.sequence}
                  className="wrap-anywhere whitespace-pre-wrap"
                >
                  {detail}
                </li>
              )
            })}
          </ol>
          {latest.failure && (
            <p className="text-sm">{failureText[latest.failure]}</p>
          )}
          {latest.retry_after && !latest.can_retry && (
            <p className="text-sm text-muted-foreground">
              可于 {dateLabel(latest.retry_after)} 后重试。
            </p>
          )}
          {latest.provider_may_have_received_request && (
            <p className="text-sm text-muted-foreground">
              模型服务可能已收到这次请求。
            </p>
          )}
          {(active || waiting || latest.can_retry) && (
            <div className="flex flex-wrap gap-2">
              {(active || waiting) && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={pending}
                  onClick={() => void submit("stop")}
                >
                  停止目标
                </Button>
              )}
              {latest.can_retry && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={pending}
                  onClick={() => void submit("retry")}
                >
                  重试目标
                </Button>
              )}
            </div>
          )}
        </div>
      )}
      {waiting && latest.kind === "draft_output" && (
        <p className="text-sm">
          请停止此目标，然后在成果编辑器中更新起草要求、版本或授权来源并重新生成。
        </p>
      )}
      {query.data && !active && (!waiting || canResume) && (
        <form
          className="grid gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            if (canSubmit) void submit(waiting ? "resume" : "start")
          }}
        >
          {!waiting && (
            <label className="grid gap-2 text-sm font-medium">
              目标类型
              <select
                className="rounded-md border bg-background px-3 py-2"
                value={kind}
                disabled={pending}
                onChange={(event) => {
                  setKind(
                    event.target.value === "literature_search"
                      ? "literature_search"
                      : "discussion",
                  )
                  setApproved(false)
                }}
              >
                <option value="discussion">研究讨论</option>
                <option value="literature_search">检索文献</option>
              </select>
            </label>
          )}
          <label className="grid gap-2 text-sm font-medium">
            {waiting ? "您的补充或确认" : "本次研究目标"}
            <textarea
              className={researchTextArea}
              rows={2}
              maxLength={12000}
              value={content}
              disabled={pending}
              required
              onChange={(event) => setContent(event.target.value)}
            />
          </label>
          {isLiterature && (
            <>
              <label className="grid gap-2 text-sm font-medium">
                公开检索式
                <input
                  className="rounded-md border bg-background px-3 py-2"
                  value={publicQuery}
                  disabled={pending}
                  maxLength={512}
                  required
                  onChange={(event) => {
                    setPublicQuery(event.target.value)
                    setApproved(false)
                  }}
                />
              </label>
              <label className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={approved}
                  disabled={pending}
                  required
                  onChange={(event) => setApproved(event.target.checked)}
                />
                我确认可以将此公开检索式发送给 Europe PMC。
              </label>
            </>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-muted-foreground">
              {isLiterature
                ? "仅发送公开检索式及必要的查询参数。研究目标保留在此会话中。"
                : canResume
                  ? `仅使用本次在资料区所选的授权片段（${materialSelections.length} 项）。`
                  : "仅提交合成研究内容。"}
            </p>
            <LoadingButton
              type="submit"
              loading={pending}
              disabled={!canSubmit}
            >
              {waiting
                ? "确认并继续"
                : isLiterature
                  ? "检索 Europe PMC"
                  : "开始目标"}
            </LoadingButton>
          </div>
        </form>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </section>
  )
}
