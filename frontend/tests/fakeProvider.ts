import type { APIRequestContext } from "@playwright/test"

/**
 * The fake OpenAI-compatible model provider (backend/tests/fake_provider.py).
 * The backend under test is pointed at it, so no test calls a real, paid API.
 */
export const fakeProviderUrl =
  process.env.FAKE_PROVIDER_URL ?? "http://127.0.0.1:8765"

type Script = {
  /** Chosen when the last Message sent to the provider contains this. */
  match: string
  chunks?: string[]
  delay_seconds?: number
  fail_status?: number
  /** Fail only the first this many matching requests. */
  fail_times?: number
  /** The token usage reported at the end; null to report none. */
  usage?: { prompt_tokens: number; completion_tokens: number } | null
}

export async function scriptReply(request: APIRequestContext, script: Script) {
  const response = await request.post(`${fakeProviderUrl}/_fake/scripts`, {
    data: script,
  })
  if (!response.ok()) throw new Error(`Could not script the fake provider`)
}

type ProviderMessage = { role: string; content: string }

/** Requests the provider received whose last Message contains `match`. */
export async function receivedRequests(
  request: APIRequestContext,
  match: string,
): Promise<ProviderMessage[][]> {
  const response = await request.get(`${fakeProviderUrl}/_fake/requests`)
  const all: { body: { messages: ProviderMessage[] } }[] = await response.json()
  return all
    .map((r) => r.body.messages)
    .filter((messages) => messages.at(-1)?.content.includes(match))
}
