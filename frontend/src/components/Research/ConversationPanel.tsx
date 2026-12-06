import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useRef, useState } from "react"
import type { GrantView, ProjectView as Project } from "@/client"
import { Button } from "@/components/ui/button"
import { LoadingButton } from "@/components/ui/loading-button"
import { literatureQueryKey } from "@/lib/literatureSources"
import { randomId } from "@/lib/randomId"
import { researchApi, researchStatus } from "@/lib/researchApi"
import { LiteratureResult } from "./LiteratureResult"
import { MaterialsPanel } from "./MaterialsPanel"
import { ObjectivePanel } from "./ObjectivePanel"
import { OutputPanel } from "./OutputPanel"
import { researchTextArea } from "./ProjectEditor"
import { ProjectMemoryPanel } from "./ProjectMemoryPanel"

export function ConversationPanel({
  researcher,
  project,
  projects,
  conversation,
  onSessionExpired,
}: {
  researcher: string
  project: Project
  projects: Project[]
  conversation: string
  onSessionExpired: () => void
}) {
  const queryClient = useQueryClient()
  const key = ["research", researcher, "conversation", project.id, conversation]
  const query = useQuery({
    queryKey: key,
    retry: false,
    gcTime: 0,
    queryFn: ({ signal }) =>
      researchApi.conversation(researcher, project.id, conversation, signal),
  })
  const literature = useQuery({
    queryKey: literatureQueryKey(researcher, project.id),
    retry: false,
    gcTime: 0,
    queryFn: ({ signal }) =>
      researchApi.literatureSearches(researcher, project.id, signal),
  })
  const literatureByMessage = new Map(
    literature.data?.map((search) => [search.message_id, search]),
  )
  const [materialSelections, setMaterialSelections] = useState<GrantView[]>([])
  const [content, setContent] = useState("")
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const attempt = useRef<{ text: string; id: string }>(null)
  useEffect(() => {
    if (
      researchStatus(query.error) === 401 ||
      researchStatus(literature.error) === 401
    ) {
      onSessionExpired()
    }
  }, [query.error, literature.error, onSessionExpired])
  const missing = researchStatus(query.error) === 404

  if (query.isPending) return <p role="status">正在加载会话…</p>
  if (!query.data || missing) {
    return (
      <div className="grid justify-items-start gap-3">
        <p role="alert">
          {missing ? "无法打开此会话。" : "暂时无法加载会话。"}
        </p>
        {!missing && (
          <Button variant="outline" onClick={() => query.refetch()}>
            重试
          </Button>
        )}
      </div>
    )
  }

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,0.95fr)]">
      <div className="flex min-w-0 flex-col gap-6">
        <div className="border-b pb-4">
          <h1 className="wrap-anywhere text-2xl font-semibold">
            {project.title}
          </h1>
          <h2 className="mt-2 text-sm font-medium text-muted-foreground">
            项目会话
          </h2>
        </div>
        {query.error && (
          <div className="grid justify-items-start gap-2">
            <p role="alert" className="text-sm text-destructive">
              暂时无法刷新会话。
            </p>
            <Button variant="outline" onClick={() => query.refetch()}>
              重试刷新
            </Button>
          </div>
        )}
        {literature.error && (
          <p role="alert" className="text-sm text-destructive">
            暂时无法加载文献检索记录。
          </p>
        )}
        <ol aria-label="会话消息" className="grid gap-3">
          {query.data.messages.map((message) => {
            const search = literatureByMessage.get(message.id)
            return (
              <li
                key={message.id}
                id={`research-message-${message.id}`}
                className="scroll-mt-5 target:border-primary rounded-xl border bg-background px-5 py-4"
              >
                {message.author === "assistant" && (
                  <p className="mb-1 text-xs font-medium text-muted-foreground">
                    研究助手
                  </p>
                )}
                <p className="wrap-anywhere whitespace-pre-wrap text-sm leading-relaxed">
                  {message.content}
                </p>
                {search && <LiteratureResult search={search} />}
              </li>
            )
          })}
        </ol>
        <ProjectMemoryPanel
          researcher={researcher}
          projectId={project.id}
          conversationId={conversation}
          messages={query.data.messages}
          onSessionExpired={onSessionExpired}
        />
        <MaterialsPanel
          researcher={researcher}
          projectId={project.id}
          projects={projects}
          selections={materialSelections}
          onSelectionsChange={setMaterialSelections}
          onSessionExpired={onSessionExpired}
        />
        <ObjectivePanel
          materialSelections={materialSelections}
          onMaterialsUsed={() => setMaterialSelections([])}
          researcher={researcher}
          projectId={project.id}
          conversationId={conversation}
          onSessionExpired={onSessionExpired}
        />
        <form
          className="grid gap-3 border-t pt-5"
          onSubmit={async (event) => {
            event.preventDefault()
            const text = content.trim()
            if (!text) return
            if (attempt.current?.text !== text)
              attempt.current = { text, id: randomId() }
            setPending(true)
            setError("")
            try {
              await researchApi.appendMessage(
                researcher,
                project.id,
                conversation,
                text,
                attempt.current.id,
              )
              setContent("")
              attempt.current = null
              await queryClient.invalidateQueries({ queryKey: key })
            } catch (failure) {
              if (researchStatus(failure) === 401) onSessionExpired()
              else setError("未能保存消息，请重试。")
            } finally {
              setPending(false)
            }
          }}
        >
          <label className="grid gap-2 text-sm font-medium">
            记录研究进展
            <textarea
              className={researchTextArea}
              value={content}
              onChange={(event) => setContent(event.target.value)}
              disabled={pending}
              maxLength={12000}
              required
            />
          </label>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <LoadingButton
            type="submit"
            className="justify-self-end"
            loading={pending}
            disabled={!content.trim()}
          >
            保存消息
          </LoadingButton>
        </form>
      </div>
      <OutputPanel
        researcher={researcher}
        projectId={project.id}
        conversationId={conversation}
        materialSelections={materialSelections}
        literatureSources={
          literature.data?.flatMap((search) => search.sources) ?? []
        }
        onMaterialsUsed={() => setMaterialSelections([])}
        onSessionExpired={onSessionExpired}
      />
    </div>
  )
}
