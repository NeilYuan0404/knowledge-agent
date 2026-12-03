/**
 * Streams the assistant's reply to a Conversation from the chat endpoint.
 *
 * This reads the `text/event-stream` body with fetch rather than the generated
 * `ChatService.chat`: that client retries a failed request by re-sending the
 * POST (a second paid model call, and an endless loop on 401), and it only
 * exposes event names through callbacks.
 */

import type { Author } from "./conversationStore"

/** What the server is sent of a Message: nothing else leaves the browser. */
export type ChatMessage = { author: Author; content: string }

export type ChatStreamEvent =
  | { type: "delta"; text: string }
  | { type: "done" }
  | { type: "error"; kind: string }

export async function* streamReply(
  messages: ChatMessage[],
  signal?: AbortSignal,
): AsyncGenerator<ChatStreamEvent> {
  const response = await fetch(
    `${import.meta.env.VITE_API_URL ?? ""}/api/v1/chat/`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
        Authorization: `Bearer ${localStorage.getItem("access_token") ?? ""}`,
      },
      body: JSON.stringify({ messages }),
      signal,
    },
  )
  if (!response.ok || !response.body) {
    yield { type: "error", kind: `http_${response.status}` }
    return
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ""
  while (true) {
    const { value, done } = await reader.read()
    if (done) return
    buffer += value.replace(/\r\n/g, "\n")
    let end = buffer.indexOf("\n\n")
    while (end !== -1) {
      const event = parseEvent(buffer.slice(0, end))
      buffer = buffer.slice(end + 2)
      if (event) yield event
      end = buffer.indexOf("\n\n")
    }
  }
}

function parseEvent(block: string): ChatStreamEvent | null {
  let name = "message"
  const data: string[] = []
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) name = line.slice(6).trim()
    else if (line.startsWith("data:")) data.push(line.slice(5).trimStart())
  }
  if (data.length === 0) return null
  const payload = JSON.parse(data.join("\n"))
  switch (name) {
    case "delta":
      return { type: "delta", text: payload.text }
    case "done":
      return { type: "done" }
    case "error":
      return { type: "error", kind: payload.kind }
    default:
      return null
  }
}
