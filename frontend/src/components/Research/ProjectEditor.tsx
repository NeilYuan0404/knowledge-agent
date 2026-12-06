import { useRef, useState } from "react"
import type { ProjectView as Project } from "@/client"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import { randomId } from "@/lib/randomId"
import { researchApi, researchStatus } from "@/lib/researchApi"

export const researchTextArea =
  "min-h-28 w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm leading-relaxed outline-none focus-visible:ring-2 focus-visible:ring-ring"

export function ProjectEditor({
  researcher,
  onCreated,
  onCancel,
  onSessionExpired,
}: {
  researcher: string
  onCreated: (project: Project) => void
  onCancel: () => void
  onSessionExpired: () => void
}) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const attempt = useRef<{ title: string; question: string; id: string }>(null)

  return (
    <form
      className="mx-auto grid max-w-xl gap-5"
      onSubmit={async (event) => {
        event.preventDefault()
        const fields = new FormData(event.currentTarget)
        const title = String(fields.get("title")).trim()
        const question = String(fields.get("question")).trim()
        if (!title || !question) {
          setError("请输入项目名称和研究问题或当前障碍。")
          return
        }
        if (
          attempt.current?.title !== title ||
          attempt.current.question !== question
        ) {
          attempt.current = { title, question, id: randomId() }
        }
        setPending(true)
        setError("")
        try {
          onCreated(
            await researchApi.createProject(
              researcher,
              title,
              question,
              attempt.current.id,
            ),
          )
        } catch (failure) {
          if (researchStatus(failure) === 401) onSessionExpired()
          else setError("未能创建项目，请重试。")
        } finally {
          setPending(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">创建项目</h1>
      <label
        htmlFor="research-project-title"
        className="grid gap-2 text-sm font-medium"
      >
        项目名称
        <Input
          id="research-project-title"
          name="title"
          maxLength={160}
          required
        />
      </label>
      <label className="grid gap-2 text-sm font-medium">
        研究问题或当前障碍
        <textarea
          className={researchTextArea}
          name="question"
          maxLength={12000}
          required
        />
      </label>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button
          type="button"
          variant="outline"
          disabled={pending}
          onClick={onCancel}
        >
          取消
        </Button>
        <LoadingButton type="submit" loading={pending}>
          创建项目
        </LoadingButton>
      </div>
    </form>
  )
}
