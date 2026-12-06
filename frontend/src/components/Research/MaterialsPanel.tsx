import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useRef, useState } from "react"
import type {
  Body_research_materials_upload_material,
  GrantView,
  ProjectView,
} from "@/client"
import { Button } from "@/components/ui/button"
import { randomId } from "@/lib/randomId"
import { researchApi, researchStatus } from "@/lib/researchApi"

const kinds = {
  protocol: "研究方案",
  literature: "文献",
  code: "代码",
  dictionary: "数据字典",
  aggregate: "汇总结果",
} satisfies Record<Body_research_materials_upload_material["kind"], string>

const statuses: Record<string, string> = {
  ready: "已读取",
  partial: "部分读取",
  failed: "读取失败",
}

export function MaterialsPanel({
  researcher,
  projectId,
  projects,
  selections,
  onSelectionsChange,
  onSessionExpired,
}: {
  researcher: string
  projectId: string
  projects: ProjectView[]
  selections: GrantView[]
  onSelectionsChange: (selections: GrantView[]) => void
  onSessionExpired: () => void
}) {
  const queryClient = useQueryClient()
  const [originId, setOriginId] = useState(projectId)
  const [materialId, setMaterialId] = useState("")
  const [locators, setLocators] = useState<string[]>([])
  const [kind, setKind] =
    useState<Body_research_materials_upload_material["kind"]>("protocol")
  const [declared, setDeclared] = useState(false)
  const [file, setFile] = useState<File>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const uploadId = useRef<string>(randomId())
  const grantRequest = useRef<{ key: string; id: string }>(null)
  const materialKey = ["research", researcher, "materials", originId]
  const grantsKey = ["research", researcher, "material-grants", projectId]
  const contextKey = ["research", researcher, "material-context", projectId]
  const materials = useQuery({
    queryKey: materialKey,
    queryFn: ({ signal }) =>
      researchApi.materials(researcher, originId, signal),
    retry: false,
    gcTime: 0,
  })
  const grants = useQuery({
    queryKey: grantsKey,
    queryFn: ({ signal }) =>
      researchApi.materialGrants(researcher, projectId, signal),
    retry: false,
    gcTime: 0,
  })
  const context = useQuery({
    queryKey: contextKey,
    queryFn: ({ signal }) =>
      researchApi.materialContext(researcher, projectId, signal),
    retry: false,
    gcTime: 0,
  })
  const selected = materials.data?.find((item) => item.id === materialId)
  const recipient = grants.data?.recipient
  const loadFailed = materials.error || grants.error || context.error

  async function save(action: () => Promise<void>) {
    setBusy(true)
    setError("")
    try {
      await action()
    } catch (failure) {
      if (researchStatus(failure) === 401) onSessionExpired()
      else if (researchStatus(failure) === 422) {
        setError("无法使用此资料。请确认文件内容和所选片段符合要求。")
      } else {
        setError("暂时无法保存资料或授权。请重试。")
      }
    } finally {
      setBusy(false)
    }
  }

  function selectMaterial(id: string) {
    setMaterialId(id)
    setLocators([])
  }

  return (
    <section
      aria-labelledby="materials-title"
      className="grid gap-4 rounded-xl border p-5"
    >
      <h2 id="materials-title" className="font-semibold">
        项目资料
      </h2>
      <form
        className="grid gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          if (!file || !declared) return
          const form = event.currentTarget
          void save(async () => {
            const result = await researchApi.uploadMaterial(
              researcher,
              projectId,
              {
                request_id: uploadId.current,
                file,
                kind,
                synthetic_only: true,
              },
            )
            uploadId.current = randomId()
            setFile(undefined)
            setDeclared(false)
            form.reset()
            setOriginId(projectId)
            selectMaterial("")
            await queryClient.invalidateQueries({
              queryKey: ["research", researcher, "materials", projectId],
            })
            await queryClient.invalidateQueries({
              queryKey: ["research", researcher, "memory", projectId],
            })
            if (result.data.status !== "ready")
              setError("请查看资料的读取状态。")
          })
        }}
      >
        <label className="grid gap-1 text-sm">
          资料文件
          <input
            type="file"
            disabled={busy}
            accept=".pdf,.docx,.md,.markdown,.txt,.r"
            onChange={(event) => {
              setFile(event.target.files?.[0])
              uploadId.current = randomId()
            }}
          />
        </label>
        <label className="flex items-center gap-2 text-sm">
          资料类别
          <select
            value={kind}
            disabled={busy}
            onChange={(event) => {
              setKind(event.target.value as typeof kind)
              uploadId.current = randomId()
            }}
          >
            {Object.entries(kinds).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={declared}
            disabled={busy}
            onChange={(event) => setDeclared(event.target.checked)}
          />
          我确认这是允许上传的合成资料
        </label>
        <p className="text-xs text-muted-foreground">
          支持 PDF、DOCX、Markdown、纯文本和
          R。请勿上传任何患者级记录，包括去标识化记录。
        </p>
        <Button
          type="submit"
          className="justify-self-start"
          disabled={busy || !declared || !file}
        >
          上传资料
        </Button>
      </form>

      <label className="flex items-center gap-2 text-sm">
        资料所属项目
        <select
          value={originId}
          onChange={(event) => {
            setOriginId(event.target.value)
            selectMaterial("")
          }}
        >
          {projects.map((project) => (
            <option key={project.id} value={project.id}>
              {project.title}
            </option>
          ))}
        </select>
      </label>
      <ul className="grid gap-1 text-sm">
        {materials.data?.map((item) => (
          <li key={item.id} className="flex items-center gap-2">
            <Button
              type="button"
              variant="ghost"
              aria-pressed={materialId === item.id}
              onClick={() => selectMaterial(item.id)}
            >
              {item.filename}
            </Button>
            <span>{statuses[item.status] ?? item.status}</span>
          </li>
        ))}
      </ul>
      {selected && (
        <fieldset className="grid gap-2 rounded border p-3 text-sm">
          <legend>可查看的资料片段</legend>
          {selected.limitation && <p>{selected.limitation}</p>}
          {selected.excerpts.map((excerpt) => (
            <div key={excerpt.locator} className="grid gap-1">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={locators.includes(excerpt.locator)}
                  disabled={
                    busy ||
                    selected.status !== "ready" ||
                    !excerpt.outbound_eligible
                  }
                  onChange={(event) =>
                    setLocators(
                      event.target.checked
                        ? [...locators, excerpt.locator]
                        : locators.filter(
                            (locator) => locator !== excerpt.locator,
                          ),
                    )
                  }
                />
                选择 {excerpt.locator}
              </label>
              <p className="max-h-44 overflow-auto whitespace-pre-wrap rounded bg-muted/50 p-2">
                {excerpt.text}
              </p>
            </div>
          ))}
          {recipient && <p className="break-all">模型接收方 {recipient}</p>}
          <Button
            type="button"
            variant="outline"
            className="justify-self-start"
            disabled={
              busy || !recipient || !locators.length || locators.length > 8
            }
            onClick={() => {
              if (!recipient) return
              const key = JSON.stringify([
                originId,
                materialId,
                locators,
                recipient,
              ])
              if (grantRequest.current?.key !== key)
                grantRequest.current = { key, id: randomId() }
              const request_id = grantRequest.current.id
              void save(async () => {
                await researchApi.grantMaterial(researcher, projectId, {
                  request_id,
                  recipient,
                  origin_project_id: originId,
                  material_id: materialId,
                  locators,
                })
                grantRequest.current = null
                setLocators([])
                await queryClient.invalidateQueries({ queryKey: grantsKey })
              })
            }}
          >
            授权所选片段
          </Button>
        </fieldset>
      )}

      {grants.data?.grants.length === 0 && (
        <p className="text-sm text-muted-foreground">
          本项目暂无模型资料授权。
        </p>
      )}
      <ul className="grid gap-2 text-sm">
        {grants.data?.grants.map((grant) => {
          const chosen = selections.some((item) => item.id === grant.id)
          const grantName =
            materials.data?.find((item) => item.id === grant.material_id)
              ?.filename ?? grant.material_id
          return (
            <li key={grant.id} className="grid gap-1 rounded border p-2">
              {grant.revoked_at ? (
                <span>授权已撤回</span>
              ) : (
                <>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={chosen}
                      disabled={grant.recipient !== recipient}
                      onChange={(event) =>
                        onSelectionsChange(
                          event.target.checked
                            ? [
                                ...selections.filter(
                                  (item) =>
                                    item.material_id !== grant.material_id,
                                ),
                                grant,
                              ]
                            : selections.filter((item) => item.id !== grant.id),
                        )
                      }
                    />
                    本次目标使用 {grantName}
                  </label>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="justify-self-start"
                    disabled={busy}
                    onClick={() =>
                      void save(async () => {
                        await researchApi.revokeMaterialGrant(
                          researcher,
                          projectId,
                          grant.id,
                        )
                        onSelectionsChange(
                          selections.filter((item) => item.id !== grant.id),
                        )
                        await queryClient.invalidateQueries({
                          queryKey: grantsKey,
                        })
                      })
                    }
                  >
                    撤回授权
                  </Button>
                </>
              )}
              <span className="break-all text-xs text-muted-foreground">
                {grant.recipient} · {grant.locators.join(", ")}
              </span>
              {grant.in_flight && <p>模型可能已收到正在处理的请求。</p>}
            </li>
          )
        })}
      </ul>
      {Boolean(context.data?.length) && (
        <fieldset className="grid gap-2 text-sm">
          <legend className="font-semibold">最近发送的资料片段</legend>
          {context.data?.map((receipt) => (
            <details
              key={`${receipt.objective_id}/${receipt.step}`}
              className="rounded border p-2"
            >
              <summary>
                {new Date(receipt.dispatch_started_at).toLocaleString()} ·{" "}
                {receipt.recipient}
              </summary>
              {receipt.in_flight && <p>此请求可能已发送。</p>}
              {receipt.excerpts.map((excerpt) => (
                <div
                  key={`${excerpt.material_id}/${excerpt.locator}`}
                  className="mt-2"
                >
                  <p>
                    {excerpt.filename ?? "资料不可用"} · {excerpt.locator}
                  </p>
                  {excerpt.text && (
                    <p className="whitespace-pre-wrap">{excerpt.text}</p>
                  )}
                </div>
              ))}
            </details>
          ))}
        </fieldset>
      )}
      {(error || loadFailed) && (
        <p role="alert" className="text-sm text-destructive">
          {error || "暂时无法读取项目资料或授权记录。"}
        </p>
      )}
    </section>
  )
}
