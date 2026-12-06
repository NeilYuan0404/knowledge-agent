import { useQueryClient } from "@tanstack/react-query"
import { useRef, useState } from "react"
import type {
  GrantView,
  LiteratureSourceView,
  ObjectiveWorkspaceView,
  OutputView,
} from "@/client"
import { LoadingButton } from "@/components/ui/loading-button"
import { randomId } from "@/lib/randomId"
import {
  objectiveQueryKey,
  researchApi,
  researchStatus,
} from "@/lib/researchApi"
import { researchTextArea } from "./ProjectEditor"

export type DraftContext = {
  researcher: string
  projectId: string
  conversationId: string
  materialSelections: GrantView[]
  literatureSources: LiteratureSourceView[]
  onMaterialsUsed: () => void
  onSessionExpired: () => void
}

export function OutputDraftForm({
  output,
  disabled,
  context,
}: {
  output: OutputView
  disabled: boolean
  context: DraftContext
}) {
  const queryClient = useQueryClient()
  const [prompt, setPrompt] = useState("")
  const revisionId = output.current.id
  const [approval, setApproval] = useState({ revisionId, granted: false })
  if (approval.revisionId !== revisionId) {
    setApproval({ revisionId, granted: false })
  }
  const includeCurrent =
    approval.revisionId === revisionId &&
    approval.granted &&
    Boolean(output.current.content)
  const [sources, setSources] = useState<Record<string, string>>({})
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const attempt = useRef<{ signature: string; id: string }>(null)
  const { researcher, projectId, conversationId, materialSelections } = context
  const literatureSelections = context.literatureSources.flatMap((source) =>
    sources[source.id]
      ? [{ source_id: source.id, locator: sources[source.id] }]
      : [],
  )

  async function generate() {
    const content = prompt.trim()
    const options = {
      output_id: output.id,
      expected_revision: revisionId,
      include_current_text: includeCurrent,
      material_selections: materialSelections.map(
        ({ origin_project_id, material_id, locators }) => ({
          origin_project_id,
          material_id,
          locators,
        }),
      ),
      literature_selections: literatureSelections,
    }
    const signature = JSON.stringify({ content, options })
    if (attempt.current?.signature !== signature) {
      attempt.current = { signature, id: randomId() }
    }
    setPending(true)
    setError("")
    try {
      const latest = await researchApi.startObjective(
        researcher,
        { project_id: projectId, conversation_id: conversationId },
        {
          kind: "draft_output",
          request_id: attempt.current.id,
          content,
          options,
        },
      )
      const key = objectiveQueryKey(researcher, projectId, conversationId)
      await queryClient.cancelQueries({ queryKey: key })
      queryClient.setQueryData<ObjectiveWorkspaceView>(key, {
        latest,
        usage: latest.usage,
      })
      void queryClient.invalidateQueries({ queryKey: key })
      setPrompt("")
      setApproval({ revisionId, granted: false })
      setSources({})
      context.onMaterialsUsed()
      attempt.current = null
    } catch (failure) {
      if (researchStatus(failure) === 401) context.onSessionExpired()
      else if (researchStatus(failure) === 409) {
        setError("已有研究目标正在运行。请在会话中查看目标进度。")
      } else {
        setError("未能发起变更提议，请重试。")
      }
    } finally {
      setPending(false)
    }
  }

  return (
    <form
      className="grid gap-3 border-t pt-4"
      onSubmit={(event) => {
        event.preventDefault()
        if (prompt.trim() && !disabled && !pending) void generate()
      }}
    >
      <label className="grid gap-1 text-sm font-medium">
        起草要求
        <textarea
          className={researchTextArea}
          value={prompt}
          onChange={(event) => setPrompt(event.target.value)}
          disabled={disabled || pending}
          rows={2}
          maxLength={12000}
          required
        />
      </label>
      {output.current.content && (
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            checked={includeCurrent}
            disabled={disabled || pending}
            onChange={(event) =>
              setApproval({ revisionId, granted: event.target.checked })
            }
          />
          我授权将当前草稿正文发送给模型
        </label>
      )}
      <p className="text-xs text-muted-foreground">
        仅使用合成内容。请在资料区选择授权片段。当前已选{" "}
        {materialSelections.length} 项资料授权。
      </p>
      {context.literatureSources.length > 0 && (
        <details className="rounded-md border p-2">
          <summary className="cursor-pointer text-sm">
            选择文献来源（{literatureSelections.length}/6）
          </summary>
          <ul className="mt-2 grid gap-2">
            {context.literatureSources.map((source) => (
              <li key={source.id} className="grid gap-1 text-sm">
                <label className="grid gap-1">
                  <span className="wrap-anywhere">{source.title}</span>
                  <select
                    className="rounded-md border bg-background px-2 py-1"
                    value={sources[source.id] ?? ""}
                    disabled={
                      disabled ||
                      pending ||
                      (!sources[source.id] && literatureSelections.length >= 6)
                    }
                    onChange={(event) => {
                      const value = event.target.value
                      setSources((previous) => ({
                        ...previous,
                        [source.id]: value,
                      }))
                    }}
                  >
                    <option value="">不发送</option>
                    <option value="metadata">书目信息</option>
                    {source.reuse_allowed && source.excerpt_locator && (
                      <option value={source.excerpt_locator}>
                        已读取并允许重用的片段
                      </option>
                    )}
                  </select>
                </label>
                {sources[source.id] && sources[source.id] !== "metadata" && (
                  <p className="wrap-anywhere whitespace-pre-wrap text-xs">
                    {source.excerpt}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}
      <LoadingButton
        type="submit"
        loading={pending}
        disabled={disabled || !prompt.trim() || materialSelections.length > 6}
        className="justify-self-start"
      >
        生成变更提议
      </LoadingButton>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </form>
  )
}
