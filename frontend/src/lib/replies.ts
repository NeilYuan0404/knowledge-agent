import { useEffect, useSyncExternalStore } from "react"

import type { UsagePublic } from "@/client"
import { type ChatMessage, type ChatStreamEvent, openReply } from "./chatStream"
import type {
  ConversationStore,
  Message,
  ReplyError,
} from "./conversationStore"
import { draftKey, restoreDraft } from "./drafts"
import {
  announceReply,
  announceReplyEnded,
  isSettled,
  isStreamingElsewhere,
  subscribePresence,
  watchOtherTabs,
} from "./replyPresence"
import { isSessionExpired, signInAgain } from "./session"
import { refreshUsage, showUsage } from "./usage"

/**
 * Sends owner Messages and streams the assistant's replies into the
 * Conversation store. A reply keeps streaming into its own Conversation while
 * the owner looks at another one. Other tabs learn which Conversations this
 * tab is streaming into through `replyPresence`, and the reverse.
 */

/** Conversations this tab is streaming a reply into, with how to stop it. */
const streamingHere = new Map<string, AbortController>()
const listeners = new Set<() => void>()

/** Why a reply's request was aborted. */
const STOPPED = "stopped by the owner"
const DELETED = "Conversation deleted"

function notify() {
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  const unsubscribe = subscribePresence(listener)
  return () => {
    listeners.delete(listener)
    unsubscribe()
  }
}

function beginHere(conversationId: string, cancel: AbortController) {
  streamingHere.set(conversationId, cancel)
  announceReply(conversationId)
  notify()
}

function endHere(conversationId: string, cancel: AbortController) {
  if (streamingHere.get(conversationId) !== cancel) return
  streamingHere.delete(conversationId)
  announceReplyEnded(conversationId)
  notify()
}

export type ReplyState = {
  /** A reply is streaming into the Conversation, in this tab or another. */
  streaming: boolean
  /** This tab is streaming it, so it can stop it. */
  stoppable: boolean
  /**
   * False just after the page opens, before other tabs have said what they
   * are streaming: a reply saved as streaming may still be arriving.
   */
  settled: boolean
}

/** Whether a reply is streaming into a Conversation, and from where. */
export function useReply(conversationId: string | undefined): ReplyState {
  useEffect(watchOtherTabs, [])
  const stoppable = useSyncExternalStore(
    subscribe,
    () => conversationId !== undefined && streamingHere.has(conversationId),
  )
  const elsewhere = useSyncExternalStore(
    subscribe,
    () => conversationId !== undefined && isStreamingElsewhere(conversationId),
  )
  const settled = useSyncExternalStore(subscribe, isSettled)
  return { streaming: stoppable || elsewhere, stoppable, settled }
}

/** Ends the reply streaming into a Conversation, keeping its text so far. */
export function stopReply(conversationId: string) {
  streamingHere.get(conversationId)?.abort(STOPPED)
}

/**
 * Adds the owner's Message to a Conversation, or to a new one when
 * `conversationId` is not given, and streams the reply to it. Resolves to the
 * Conversation's id once the Message is added, while the reply goes on
 * streaming; or to undefined if it was not sent, with `content` put back as
 * the draft. If the session has expired, the owner is sent to sign in.
 */
export async function sendMessage(
  store: ConversationStore,
  conversationId: string | undefined,
  content: string,
): Promise<string | undefined> {
  const earlier = conversationId
    ? (store.get(conversationId)?.messages ?? [])
    : []
  const started = await start(conversationId, [
    ...relayable(earlier),
    { author: "owner", content },
  ])
  if (!started.ok) {
    restoreDraft(draftKey(conversationId), content)
    refused(started, conversationId)
    return undefined
  }

  let id = conversationId
  if (!id) {
    id = store.create().id
    beginHere(id, started.stream.cancel)
  }
  store.appendMessage(id, { author: "owner", content, status: "complete" })
  const reply = store.appendMessage(id, {
    author: "assistant",
    content: "",
    status: "streaming",
  })
  void finish({ store, conversationId: id, replyId: reply.id }, started.stream)
  return id
}

/**
 * Streams a new reply into the Conversation's last Message, a failed reply,
 * by sending the Conversation up to the last owner Message again.
 */
export async function retryReply(
  store: ConversationStore,
  conversationId: string,
): Promise<void> {
  const messages = store.get(conversationId)?.messages ?? []
  const failed = messages[messages.length - 1]
  if (failed?.author !== "assistant" || failed.status !== "error") return
  const started = await start(conversationId, relayable(messages.slice(0, -1)))
  if (!started.ok) {
    refused(started, conversationId)
    return
  }
  store.updateMessage(conversationId, failed.id, {
    content: "",
    status: "streaming",
    error: undefined,
  })
  void finish({ store, conversationId, replyId: failed.id }, started.stream)
}

/** Only Messages that make sense to the model: no failed or empty replies. */
function relayable(messages: Message[]): ChatMessage[] {
  return messages
    .filter((m) => m.status !== "error" && m.content !== "")
    .map(({ author, content }) => ({ author, content }))
}

type Events = AsyncGenerator<ChatStreamEvent>

/** A reply the server has agreed to give, or one it couldn't be asked for. */
type ReplyStream = {
  /** Aborted, with STOPPED or DELETED as the reason, to end the reply. */
  cancel: AbortController
  events: Events
}

type Refusal = { ok: false; signedOut: boolean }
type Started = { ok: true; stream: ReplyStream } | Refusal

function refused({ signedOut }: Refusal, conversationId: string | undefined) {
  if (signedOut) {
    signInAgain(conversationId ? `/?conversation=${conversationId}` : "/")
  }
}

/**
 * Asks the server for a reply before anything is added to the Conversation,
 * so an expired session, another tab's reply or a Stop this early leaves it
 * untouched. A server that can't be reached still starts the reply, so that
 * it fails visibly, with Retry.
 */
async function start(
  conversationId: string | undefined,
  messages: ChatMessage[],
): Promise<Started> {
  if (
    conversationId &&
    (streamingHere.has(conversationId) || isStreamingElsewhere(conversationId))
  ) {
    return { ok: false, signedOut: false }
  }
  const cancel = new AbortController()
  // A new Conversation is marked once it has an id, in `sendMessage`.
  if (conversationId) beginHere(conversationId, cancel)
  const refuse = (signedOut: boolean): Refusal => {
    if (conversationId) endHere(conversationId, cancel)
    return { ok: false, signedOut }
  }

  try {
    const opened = await openReply(messages, cancel.signal)
    if (isSessionExpired(opened.status)) return refuse(true)
    const events = opened.status === 200 ? opened.events : noReply()
    return { ok: true, stream: { cancel, events } }
  } catch {
    if (cancel.signal.aborted) return refuse(false)
    return { ok: true, stream: { cancel, events: noReply() } }
  }
}

/** The events of a reply the server did not give. */
async function* noReply(): Events {
  yield { type: "error", kind: "connection_error" }
}

/** The Message a reply streams into. */
type ReplyTarget = {
  store: ConversationStore
  conversationId: string
  replyId: string
}

/** Streams the reply into its Message, then saves how it ended. */
async function finish(target: ReplyTarget, { cancel, events }: ReplyStream) {
  const { store, conversationId, replyId } = target
  // Deleting the Conversation cancels its reply, so no more tokens are spent.
  const unsubscribe = store.subscribe(() => {
    if (!store.get(conversationId)) cancel.abort(DELETED)
  })

  let ending: Ending
  try {
    ending = await read(target, events)
  } catch {
    ending =
      cancel.signal.reason === STOPPED
        ? { status: "stopped" }
        : { status: "error", error: "connection" }
  } finally {
    unsubscribe()
  }

  // A reply stopped or cut off has no final event to bring usage with it. The
  // server may record a stopped reply's usage just after this fetch, in which
  // case the indicator catches up with the next reply.
  if (ending.usage) showUsage(ending.usage)
  else refreshUsage()
  if (cancel.signal.reason !== DELETED) {
    store.updateMessage(conversationId, replyId, {
      status: ending.status,
      ...(ending.status === "error" ? { error: ending.error } : {}),
    })
  }
  endHere(conversationId, cancel)
}

type Ending = (
  | { status: "complete" | "stopped" }
  | { status: "error"; error: ReplyError }
) & {
  /** This month's usage, from the reply's final event. */
  usage?: UsagePublic
}

async function read(
  { store, conversationId, replyId }: ReplyTarget,
  events: Events,
): Promise<Ending> {
  let text = ""
  for await (const event of events) {
    if (event.type === "delta") {
      text += event.text
      store.updateMessage(conversationId, replyId, { content: text })
      continue
    }
    if (event.type === "done") {
      return { status: "complete", usage: event.usage }
    }
    return {
      status: "error",
      error: event.kind === "provider_error" ? "provider" : "connection",
      usage: event.usage,
    }
  }
  // The connection closed before the server said the reply was over.
  return { status: "error", error: "connection" }
}
