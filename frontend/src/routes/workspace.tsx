import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { FolderClosed, Plus } from "lucide-react"
import { useCallback, useEffect, useState } from "react"
import { z } from "zod"
import type { ProjectView as Project } from "@/client"
import { ConversationPanel } from "@/components/Research/ConversationPanel"
import { ProjectEditor } from "@/components/Research/ProjectEditor"
import { SignIn } from "@/components/Research/SignIn"
import { Button } from "@/components/ui/button"
import { LoadingButton } from "@/components/ui/loading-button"
import { researchApi, researchStatus } from "@/lib/researchApi"

const sessionKey = ["research-session"]
const searchSchema = z.object({
  project: z.uuid().optional().catch(undefined),
  conversation: z.uuid().optional().catch(undefined),
})

export const Route = createFileRoute("/workspace")({
  validateSearch: searchSchema,
  component: Workspace,
  head: () => ({ meta: [{ title: "Research OS · 研究工作区" }] }),
})

function Workspace() {
  const queryClient = useQueryClient()
  const session = useQuery({
    queryKey: sessionKey,
    queryFn: async ({ signal }) => {
      try {
        return await researchApi.session(signal)
      } catch (failure) {
        if (researchStatus(failure) === 401) return null
        throw failure
      }
    },
    retry: false,
    gcTime: 0,
  })

  const clearSession = useCallback(() => {
    void queryClient.cancelQueries({ queryKey: sessionKey })
    queryClient.removeQueries({ queryKey: ["research"] })
    queryClient.setQueryData(sessionKey, null)
  }, [queryClient])

  return (
    <div lang="zh-CN" className="min-h-svh bg-background text-foreground">
      {session.isPending ? (
        <p role="status" className="p-8">
          正在检查登录状态…
        </p>
      ) : session.error ? (
        <div className="grid justify-items-start gap-3 p-8">
          <p role="alert">暂时无法连接工作区。</p>
          <Button variant="outline" onClick={() => session.refetch()}>
            重试
          </Button>
        </div>
      ) : session.data ? (
        <PrivateWorkspace
          key={session.data}
          researcher={session.data}
          onSessionExpired={clearSession}
        />
      ) : (
        <main className="px-5">
          <SignIn onSignedIn={() => session.refetch()} />
        </main>
      )}
    </div>
  )
}

function PrivateWorkspace({
  researcher,
  onSessionExpired,
}: {
  researcher: string
  onSessionExpired: () => void
}) {
  const queryClient = useQueryClient()
  const navigate = Route.useNavigate()
  const selection = Route.useSearch()
  const [creating, setCreating] = useState(false)
  const [loggingOut, setLoggingOut] = useState(false)
  const [logoutFailed, setLogoutFailed] = useState(false)
  const projectsKey = ["research", researcher, "projects"]
  const projects = useQuery({
    queryKey: projectsKey,
    queryFn: ({ signal }) => researchApi.listProjects(researcher, signal),
    retry: false,
    gcTime: 0,
  })
  useEffect(() => {
    if (researchStatus(projects.error) === 401) {
      onSessionExpired()
    }
  }, [projects.error, onSessionExpired])
  const current = projects.data?.find(
    (project) => project.id === selection.project,
  )

  function openProject(project: Project) {
    setCreating(false)
    navigate({
      search: { project: project.id, conversation: project.conversation_id },
    })
  }

  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-8">
      <header className="flex items-center justify-between gap-3 border-b py-5">
        <span className="text-lg font-semibold tracking-tight">
          Research OS
        </span>
        <LoadingButton
          variant="outline"
          size="sm"
          loading={loggingOut}
          onClick={async () => {
            setLoggingOut(true)
            setLogoutFailed(false)
            try {
              await researchApi.logout(researcher)
              onSessionExpired()
            } catch (failure) {
              if (researchStatus(failure) === 401) onSessionExpired()
              else setLogoutFailed(true)
            } finally {
              setLoggingOut(false)
            }
          }}
        >
          退出登录
        </LoadingButton>
      </header>
      {logoutFailed && (
        <p role="alert" className="mt-4 text-sm text-destructive">
          退出登录失败，请重试。
        </p>
      )}
      <div className="grid gap-5 py-6 md:grid-cols-[15rem_minmax(0,1fr)] md:gap-8 md:py-8">
        <aside className="rounded-2xl border bg-card p-4 self-start">
          <div className="mb-3 flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">我的项目</h2>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setCreating(true)}
            >
              <Plus aria-hidden="true" /> 新建项目
            </Button>
          </div>
          {projects.isPending && (
            <p role="status" className="p-2 text-sm">
              正在加载项目…
            </p>
          )}
          {projects.error && (
            <p role="alert" className="p-2 text-sm">
              无法加载项目。
            </p>
          )}
          {projects.data?.length === 0 && (
            <p className="p-2 text-sm text-muted-foreground">暂无项目</p>
          )}
          <nav aria-label="我的项目" className="grid gap-1">
            {projects.data?.map((project) => (
              <Link
                key={project.id}
                to="/workspace"
                search={{
                  project: project.id,
                  conversation: project.conversation_id,
                }}
                activeOptions={{ exact: true }}
                activeProps={{
                  className: "bg-accent font-semibold text-accent-foreground",
                }}
                className="flex min-w-0 items-center gap-2 rounded-lg px-2.5 py-2 text-sm hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
                onClick={() => setCreating(false)}
              >
                <FolderClosed
                  aria-hidden="true"
                  className="size-4 shrink-0 text-muted-foreground"
                />
                <span className="wrap-anywhere min-w-0">{project.title}</span>
              </Link>
            ))}
          </nav>
        </aside>
        <main className="min-h-80 rounded-2xl border bg-card p-5 md:p-8">
          {creating ? (
            <ProjectEditor
              researcher={researcher}
              onCreated={(project) => {
                queryClient.setQueryData<Project[]>(projectsKey, (previous) => [
                  project,
                  ...(previous ?? []).filter(({ id }) => id !== project.id),
                ])
                void queryClient.invalidateQueries({ queryKey: projectsKey })
                openProject(project)
              }}
              onCancel={() => setCreating(false)}
              onSessionExpired={onSessionExpired}
            />
          ) : projects.isPending ? (
            <p role="status">正在打开工作区…</p>
          ) : projects.error ? (
            <Button variant="outline" onClick={() => projects.refetch()}>
              重新加载项目
            </Button>
          ) : current ? (
            <ConversationPanel
              researcher={researcher}
              key={`${current.id}/${selection.conversation ?? current.conversation_id}`}
              project={current}
              projects={projects.data ?? []}
              conversation={selection.conversation ?? current.conversation_id}
              onSessionExpired={onSessionExpired}
            />
          ) : selection.project ? (
            <p role="alert">无法打开此会话。</p>
          ) : (
            <div className="grid min-h-60 content-center justify-items-center gap-3 text-center">
              <h1 className="text-2xl font-semibold">研究工作区</h1>
              <p className="text-sm text-muted-foreground">
                选择已有项目，或新建项目来记录研究问题。
              </p>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}
