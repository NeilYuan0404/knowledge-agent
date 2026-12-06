import { useEffect, useState } from "react"

import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import { researchApi, researchStatus } from "@/lib/researchApi"

export function SignIn({ onSignedIn }: { onSignedIn: () => void }) {
  const [invitation, setInvitation] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const [enrolled, setEnrolled] = useState(false)

  useEffect(() => {
    function readInvitation() {
      const token = new URLSearchParams(window.location.hash.slice(1)).get(
        "invite",
      )
      if (!token) return

      setInvitation(token)
      setError("")
      setEnrolled(false)
      window.history.replaceState(
        window.history.state,
        "",
        window.location.pathname + window.location.search,
      )
    }

    readInvitation()
    window.addEventListener("hashchange", readInvitation)
    return () => window.removeEventListener("hashchange", readInvitation)
  }, [])

  return (
    <section className="mx-auto mt-16 w-full max-w-md rounded-2xl border bg-card p-7 shadow-sm md:mt-24">
      <h1 className="mb-2 text-2xl font-semibold">
        {invitation ? "激活 Research OS 账号" : "登录 Research OS"}
      </h1>
      <p className="mb-6 text-sm text-muted-foreground">
        邀请制研究工作区。请仅使用合成数据。
      </p>
      {enrolled && (
        <p role="status" className="mb-4 text-sm">
          账号已激活，请使用受邀邮箱登录。
        </p>
      )}
      <form
        key={invitation ? "enrollment" : "login"}
        className="grid gap-4"
        onSubmit={async (event) => {
          event.preventDefault()
          const form = new FormData(event.currentTarget)
          const password = String(form.get("password"))
          setPending(true)
          setError("")
          try {
            if (invitation) {
              await researchApi.enroll(invitation, password)
              setInvitation(null)
              setEnrolled(true)
            } else {
              await researchApi.login(String(form.get("email")), password)
              onSignedIn()
            }
          } catch (failure) {
            const status = researchStatus(failure)
            if (status === 401) {
              setError("邮箱或密码不正确，或账号尚未激活。")
            } else if (invitation && (status === 400 || status === 422)) {
              setError("此邀请无效或已过期，请联系提供邀请的人。")
            } else {
              setError("暂时无法完成请求，请重试。")
            }
          } finally {
            setPending(false)
          }
        }}
      >
        {!invitation && (
          <label
            htmlFor="research-email"
            className="grid gap-2 text-sm font-medium"
          >
            邮箱
            <Input
              id="research-email"
              name="email"
              type="email"
              autoComplete="username"
              required
            />
          </label>
        )}
        <label
          htmlFor="research-password"
          className="grid gap-2 text-sm font-medium"
        >
          {invitation ? "设置密码" : "密码"}
          <Input
            id="research-password"
            name="password"
            type="password"
            autoComplete={invitation ? "new-password" : "current-password"}
            minLength={invitation ? 12 : 1}
            maxLength={128}
            required
          />
        </label>
        {invitation && (
          <p className="text-sm text-muted-foreground">密码至少 12 个字符。</p>
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <LoadingButton type="submit" loading={pending}>
          {invitation ? "领取邀请" : "登录"}
        </LoadingButton>
      </form>
    </section>
  )
}
