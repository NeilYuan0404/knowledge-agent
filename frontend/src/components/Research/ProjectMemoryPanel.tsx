import { useQuery } from "@tanstack/react-query"
import { useEffect, useRef, useState } from "react"
import type {
  MessageView,
  ProposalInput,
  ProposalView,
  SourceOption,
  SourceOrigin,
} from "@/client"
import { Button } from "@/components/ui/button"
import { LoadingButton } from "@/components/ui/loading-button"
import { randomId } from "@/lib/randomId"
import { researchApi, researchStatus } from "@/lib/researchApi"
import { researchTextArea } from "./ProjectEditor"

const kindLabels: Record<ProposalInput["kind"], string> = {
  decision: "研究决策",
  key_parameter: "关键参数",
  protocol_change: "方案变更",
  task_completion: "任务完成",
  open_question: "待解问题",
}
const accessLabels: Record<string, string> = {
  metadata: "文献记录",
  abstract: "摘要",
  full_text: "全文片段",
  complete: "已读取",
  partial: "部分读取",
}
const selectStyle = "w-full rounded-md border bg-background p-2 text-sm"

function displayAccess(level: string | null | undefined) {
  return level ? (accessLabels[level] ?? level) : ""
}

function sourceKey(source: SourceOrigin) {
  return `${source.kind}/${source.source_id}/${source.locator ?? ""}`
}

function proposalError(failure: unknown) {
  switch (researchStatus(failure)) {
    case 404:
    case 422:
      return "消息或来源已不可用。请更新所选条目。"
    case 409:
      return "项目记忆已更新，请重新审阅。"
    default:
      return "保存失败，请重试。"
  }
}

export function ProjectMemoryPanel({
  researcher,
  projectId,
  conversationId,
  messages,
  onSessionExpired,
}: {
  researcher: string
  projectId: string
  conversationId: string
  messages: MessageView[]
  onSessionExpired: () => void
}) {
  const query = useQuery({
    queryKey: ["research", researcher, "memory", projectId],
    retry: false,
    gcTime: 0,
    queryFn: ({ signal }) =>
      researchApi.projectMemory(researcher, projectId, signal),
  })
  const [review, setReview] = useState<{ version: number; ids: string[] }>()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const confirmation = useRef<{ signature: string; id: string }>(null)

  useEffect(() => {
    if (researchStatus(query.error) === 401) onSessionExpired()
  }, [query.error, onSessionExpired])

  const memory = query.data
  const proposed = memory?.proposed ?? []
  const confirmed = memory?.confirmed ?? []
  const questions = memory?.open_questions ?? []
  const reviewed =
    review && review.version === memory?.version ? review.ids : []

  return (
    <section
      aria-labelledby="project-memory-heading"
      className="grid gap-4 rounded-xl border p-4 sm:p-5"
    >
      <h2 id="project-memory-heading" className="font-semibold">
        项目记忆
      </h2>
      {query.isPending && (
        <p role="status" className="text-sm">
          正在加载项目记忆…
        </p>
      )}
      {query.error && (
        <div className="grid justify-items-start gap-2">
          <p role="alert" className="text-sm">
            无法加载项目记忆。
          </p>
          <Button variant="outline" size="sm" onClick={() => query.refetch()}>
            重试
          </Button>
        </div>
      )}
      {memory && (
        <>
          <section aria-labelledby="memory-proposed" className="grid gap-2">
            <h3 id="memory-proposed" className="text-sm font-semibold">
              待确认提议
            </h3>
            {proposed.length ? (
              <>
                <ul className="grid gap-2">
                  {proposed.map((proposal) => (
                    <MemoryItem
                      key={proposal.id}
                      proposal={proposal}
                      projectId={projectId}
                      conversationId={conversationId}
                      onSelect={(checked) => {
                        setError("")
                        setReview({
                          version: memory.version,
                          ids: checked
                            ? [...reviewed, proposal.id]
                            : reviewed.filter((id) => id !== proposal.id),
                        })
                      }}
                      checked={reviewed.includes(proposal.id)}
                      disabled={
                        pending ||
                        (reviewed.length >= 30 &&
                          !reviewed.includes(proposal.id))
                      }
                    />
                  ))}
                </ul>
                <LoadingButton
                  size="sm"
                  className="justify-self-start"
                  loading={pending}
                  disabled={!reviewed.length}
                  onClick={async () => {
                    const proposal_ids = [...reviewed].sort()
                    const signature = JSON.stringify([
                      memory.version,
                      proposal_ids,
                    ])
                    if (confirmation.current?.signature !== signature) {
                      confirmation.current = { signature, id: randomId() }
                    }
                    setPending(true)
                    setError("")
                    try {
                      await researchApi.confirmProposals(
                        researcher,
                        projectId,
                        {
                          request_id: confirmation.current.id,
                          expected_version: memory.version,
                          proposal_ids,
                        },
                      )
                      confirmation.current = null
                      setReview(undefined)
                      await query.refetch()
                    } catch (failure) {
                      const status = researchStatus(failure)
                      if (status === 401) {
                        onSessionExpired()
                      } else {
                        setError(proposalError(failure))
                        if (
                          status === 409 ||
                          status === 404 ||
                          status === 422
                        ) {
                          setReview(undefined)
                          void query.refetch()
                        }
                      }
                    } finally {
                      setPending(false)
                    }
                  }}
                >
                  确认所选提议（{reviewed.length}）
                </LoadingButton>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">暂无待确认提议</p>
            )}
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
          </section>
          <MemoryList
            heading="已确认记录"
            id="memory-confirmed"
            entries={confirmed}
            projectId={projectId}
            conversationId={conversationId}
          />
          <MemoryList
            heading="待解问题"
            id="memory-open-questions"
            entries={questions}
            projectId={projectId}
            conversationId={conversationId}
          />
          <ProposalForm
            researcher={researcher}
            projectId={projectId}
            conversationId={conversationId}
            messages={messages}
            sources={memory.available_sources ?? []}
            onSaved={async () => {
              await query.refetch()
            }}
            onSessionExpired={onSessionExpired}
          />
        </>
      )}
    </section>
  )
}

function MemoryList({
  heading,
  id,
  entries,
  projectId,
  conversationId,
}: {
  heading: string
  id: string
  entries: ProposalView[]
  projectId: string
  conversationId: string
}) {
  return (
    <section aria-labelledby={id} className="grid gap-2">
      <h3 id={id} className="text-sm font-semibold">
        {heading}
      </h3>
      {entries.length > 0 ? (
        <ul className="grid gap-2">
          {entries.map((proposal) => (
            <MemoryItem
              key={proposal.id}
              proposal={proposal}
              projectId={projectId}
              conversationId={conversationId}
            />
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">暂无{heading}</p>
      )}
    </section>
  )
}

function MemoryItem({
  proposal,
  projectId,
  conversationId,
  checked,
  disabled,
  onSelect,
}: {
  proposal: ProposalView
  projectId: string
  conversationId: string
  checked?: boolean
  disabled?: boolean
  onSelect?: (value: boolean) => void
}) {
  const message = proposal.message
  const anchor = `#research-message-${message.message_id}`
  const messageUrl =
    message.conversation_id === conversationId
      ? anchor
      : `/workspace?project=${projectId}&conversation=${message.conversation_id}${anchor}`
  return (
    <li className="grid gap-2 rounded-lg border bg-background px-3 py-2.5 text-sm">
      <div className="font-medium text-muted-foreground">
        {kindLabels[proposal.kind]}
      </div>
      {onSelect ? (
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            className="mt-1"
            checked={checked}
            disabled={
              disabled ||
              proposal.sources.some((source) => source.available === false)
            }
            onChange={(event) => onSelect(event.target.checked)}
          />
          <span className="wrap-anywhere whitespace-pre-wrap">
            {proposal.statement}
          </span>
        </label>
      ) : (
        <p className="wrap-anywhere whitespace-pre-wrap">
          {proposal.statement}
        </p>
      )}
      {proposal.rationale && (
        <p className="wrap-anywhere whitespace-pre-wrap text-muted-foreground">
          {proposal.rationale}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <a className="underline underline-offset-4" href={messageUrl}>
          原始消息
        </a>
        <span className="text-muted-foreground">
          {message.author === "assistant" ? "研究助手" : "研究者"}
        </span>
        {proposal.confirmation && (
          <time
            dateTime={proposal.confirmation.confirmed_at}
            className="text-muted-foreground"
          >
            {new Date(proposal.confirmation.confirmed_at).toLocaleString(
              "zh-CN",
            )}
          </time>
        )}
      </div>
      {proposal.sources.length > 0 && (
        <ul aria-label="来源" className="grid gap-1 text-muted-foreground">
          {proposal.sources.map((source) => {
            const url =
              source.kind === "material"
                ? `/api/v1/research/projects/${projectId}/materials/${source.source_id}/file`
                : source.url
            return (
              <li key={sourceKey(source)} className="wrap-anywhere">
                {source.available === false ? (
                  <span>
                    来源已不可用{source.locator && ` · ${source.locator}`}
                  </span>
                ) : (
                  <details>
                    <summary className="cursor-pointer">
                      {[
                        source.title,
                        source.locator,
                        displayAccess(source.access_level),
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </summary>
                    {url && (
                      <a
                        className="underline underline-offset-4"
                        href={url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        查看来源
                      </a>
                    )}
                    {source.excerpt && (
                      <p className="whitespace-pre-wrap">{source.excerpt}</p>
                    )}
                  </details>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </li>
  )
}

function ProposalForm({
  researcher,
  projectId,
  conversationId,
  messages,
  sources,
  onSaved,
  onSessionExpired,
}: {
  researcher: string
  projectId: string
  conversationId: string
  messages: MessageView[]
  sources: SourceOption[]
  onSaved: () => Promise<void>
  onSessionExpired: () => void
}) {
  const [kind, setKind] = useState<ProposalInput["kind"]>("decision")
  const [statement, setStatement] = useState("")
  const [rationale, setRationale] = useState("")
  const [messageId, setMessageId] = useState<number>()
  const [selectedSources, setSelectedSources] = useState<SourceOrigin[]>([])
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const attempt = useRef<{ signature: string; id: string }>(null)
  const originalId = messageId
  const sourceOptions = sources.flatMap(
    ({ kind, source_id, title, locators, access_level }) =>
      locators.map((locator) => ({
        label: [title, locator, displayAccess(access_level)]
          .filter(Boolean)
          .join(" · "),
        origin: { kind, source_id, locator },
      })),
  )

  return (
    <form
      className="grid gap-3 border-t pt-4 text-sm"
      onSubmit={async (event) => {
        event.preventDefault()
        if (!statement.trim() || !originalId) return
        const draft: Omit<ProposalInput, "request_id"> = {
          kind,
          statement: statement.trim(),
          rationale: rationale.trim() || null,
          message: { conversation_id: conversationId, message_id: originalId },
          sources: selectedSources,
        }
        const signature = JSON.stringify(draft)
        if (attempt.current?.signature !== signature) {
          attempt.current = { signature, id: randomId() }
        }
        setPending(true)
        setError("")
        try {
          await researchApi.recordProposal(researcher, projectId, {
            ...draft,
            request_id: attempt.current.id,
          })
          setStatement("")
          setRationale("")
          setSelectedSources([])
          attempt.current = null
          await onSaved()
        } catch (failure) {
          if (researchStatus(failure) === 401) onSessionExpired()
          else setError(proposalError(failure))
        } finally {
          setPending(false)
        }
      }}
    >
      <h3 className="font-semibold">添加到项目记忆</h3>
      <label className="grid gap-1.5">
        记录类型
        <select
          className={selectStyle}
          value={kind}
          onChange={(event) =>
            setKind(event.target.value as ProposalInput["kind"])
          }
          disabled={pending}
        >
          {Object.entries(kindLabels).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="grid gap-1.5">
        内容
        <textarea
          className={researchTextArea}
          value={statement}
          onChange={(event) => setStatement(event.target.value)}
          disabled={pending}
          required
          maxLength={4000}
          rows={2}
        />
      </label>
      <label className="grid gap-1.5">
        理由（可选）
        <textarea
          className={researchTextArea}
          value={rationale}
          onChange={(event) => setRationale(event.target.value)}
          disabled={pending}
          maxLength={4000}
          rows={2}
        />
      </label>
      <label className="grid gap-1.5">
        来源消息
        <select
          className={selectStyle}
          value={originalId ?? ""}
          onChange={(event) =>
            setMessageId(
              event.target.value ? Number(event.target.value) : undefined,
            )
          }
          disabled={pending || !messages.length}
          required
        >
          <option value="">选择原始消息</option>
          {messages.map((message) => (
            <option key={message.id} value={message.id}>
              {message.author === "assistant" ? "研究助手" : "研究者"} ·{" "}
              {message.content.replace(/\s+/g, " ").slice(0, 120)}
            </option>
          ))}
        </select>
      </label>
      {sourceOptions.length > 0 && (
        <label className="grid gap-1.5">
          添加材料或文献来源
          <select
            className={selectStyle}
            value=""
            disabled={pending || selectedSources.length >= 20}
            onChange={(event) => {
              const option = sourceOptions.find(
                ({ origin }) => sourceKey(origin) === event.target.value,
              )
              if (option)
                setSelectedSources([...selectedSources, option.origin])
            }}
          >
            <option value="">选择来源位置</option>
            {sourceOptions.map(({ label, origin }) => (
              <option
                key={sourceKey(origin)}
                value={sourceKey(origin)}
                disabled={selectedSources.some(
                  (source) => sourceKey(source) === sourceKey(origin),
                )}
              >
                {label}
              </option>
            ))}
          </select>
        </label>
      )}
      {selectedSources.length > 0 && (
        <ul aria-label="已选择的来源" className="grid gap-1">
          {selectedSources.map((origin) => {
            const key = sourceKey(origin)
            const label =
              sourceOptions.find(
                ({ origin: option }) => sourceKey(option) === key,
              )?.label ?? key
            return (
              <li key={key} className="flex flex-wrap items-center gap-2">
                {label}
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={pending}
                  aria-label={`移除 ${label}`}
                  onClick={() =>
                    setSelectedSources(
                      selectedSources.filter(
                        (source) => sourceKey(source) !== key,
                      ),
                    )
                  }
                >
                  移除
                </Button>
              </li>
            )
          })}
        </ul>
      )}
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      <LoadingButton
        type="submit"
        size="sm"
        loading={pending}
        disabled={!statement.trim() || !originalId}
        className="justify-self-start"
      >
        {kind === "open_question" ? "保存待解问题" : "保存待确认提议"}
      </LoadingButton>
    </form>
  )
}
