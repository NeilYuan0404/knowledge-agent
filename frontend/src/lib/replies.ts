import { useSyncExternalStore } from "react"

import { streamReply } from "./chatStream"
import type { ConversationStore } from "./conversationStore"

/**
 * Sends owner Messages and streams the assistant's replies into the
 * Conversation store. A reply keeps streaming into its own Conversation while
 * the owner looks at another one.
 */

export type ReplyState = { streaming: boolean; error: string | null }

const idle: ReplyState = { streaming: false, error: null }
const states = new Map<string, ReplyState>()
const listeners = new Set<() => void>()

function setState(conversationId: string, state: ReplyState) {
  states.set(conversationId, state)
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Whether a Conversation's reply is streaming, and why the last one failed. */
export function useReply(conversationId: string | undefined): ReplyState {
  return useSyncExternalStore(subscribe, () =>
    conversationId ? (states.get(conversationId) ?? idle) : idle,
  )
}

/** Adds the owner's Message to a Conversation and streams the reply to it. */
export async function sendMessage(
  store: ConversationStore,
  conversationId: string,
  content: string,
) {
  if (states.get(conversationId)?.streaming) return
  store.appendMessage(conversationId, {
    author: "owner",
    content,
    status: "complete",
  })
  // Only Messages that make sense to the model are relayed: failed replies,
  // and replies cut off before any text arrived, are left out.
  const relayed = (store.get(conversationId)?.messages ?? [])
    .filter((m) => m.status !== "error" && m.content !== "")
    .map(({ author, content }) => ({ author, content }))
  const reply = store.appendMessage(conversationId, {
    author: "assistant",
    content: "",
    status: "stopped",
  })
  setState(conversationId, { streaming: true, error: null })

  // Deleting the Conversation cancels its reply, so no more tokens are spent.
  const cancel = new AbortController()
  const unsubscribe = store.subscribe(() => {
    if (!store.get(conversationId)) cancel.abort()
  })

  let text = ""
  let ended = false
  let error: string | null = null
  const fail = (message: string) => {
    error = message
    store.updateMessage(conversationId, reply.id, { status: "error" })
  }
  try {
    for await (const event of streamReply(relayed, cancel.signal)) {
      if (event.type === "delta") {
        text += event.text
        store.updateMessage(conversationId, reply.id, { content: text })
      } else if (event.type === "done") {
        ended = true
        store.updateMessage(conversationId, reply.id, { status: "complete" })
      } else if (event.type === "error") {
        ended = true
        fail("The model provider failed to reply. Please try again.")
      }
    }
    // The connection closed before the server said the reply was over.
    if (!ended) throw new Error("Reply stream ended early")
  } catch {
    if (!cancel.signal.aborted) {
      fail("Could not reach the server. Please try again.")
    }
  } finally {
    unsubscribe()
    if (cancel.signal.aborted) states.delete(conversationId)
    else setState(conversationId, { streaming: false, error })
  }
}
