import { useEffect, useSyncExternalStore } from "react"

import { type ChatMessage, type ChatStreamEvent, openReply } from "./chatStream"
import type {
  ConversationStore,
  Message,
  ReplyError,
} from "./conversationStore"
import { draftKey, restoreDraft } from "./drafts"
import { signInAgain } from "./session"

/**
 * Sends owner Messages and streams the assistant's replies into the
 * Conversation store. A reply keeps streaming into its own Conversation while
 * the owner looks at another one.
 *
 * Only one reply streams into a Conversation at a time, across tabs: the tab
 * streaming it holds a Web Lock named after the Conversation, which the
 * browser releases if that tab closes. Other tabs look at the held locks to
 * tell a reply still arriving from one cut off. Web Locks need a secure
 * context (HTTPS or localhost); without them, each tab knows only about its
 * own replies.
 */

/** Conversations this tab is streaming a reply into, with how to stop it. */
const local = new Map<string, AbortController>()
/** Conversations another tab is streaming a reply into. */
let elsewhere = new Set<string>()
const listeners = new Set<() => void>()

const LOCK_PREFIX = "knowledge-agent:reply:"
const locks: LockManager | undefined = globalThis.navigator?.locks
/** How often to check again while another tab streams, in case it crashes. */
const POLL_MS = 2000

const STOP = "stop"
const DELETED = "deleted"

function notify() {
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

let checking: Promise<void> | null = null
let checkAgain = false
let poll: ReturnType<typeof setTimeout> | undefined

/** Learns which Conversations other tabs are streaming into. */
function checkOtherTabs(): void {
  if (!locks) return
  if (checking) {
    checkAgain = true
    return
  }
  checking = (async () => {
    try {
      const { held = [] } = await locks.query()
      const ids = new Set(
        held
          .map((lock) => lock.name ?? "")
          .filter((name) => name.startsWith(LOCK_PREFIX))
          .map((name) => name.slice(LOCK_PREFIX.length))
          .filter((id) => !local.has(id)),
      )
      const same =
        ids.size === elsewhere.size && [...ids].every((id) => elsewhere.has(id))
      if (!same) {
        elsewhere = ids
        notify()
      }
      clearTimeout(poll)
      if (ids.size > 0) poll = setTimeout(checkOtherTabs, POLL_MS)
    } catch {
      // Leave what is known as it is.
    } finally {
      checking = null
      if (checkAgain) {
        checkAgain = false
        checkOtherTabs()
      }
    }
  })()
}

/**
 * Takes the Conversation's reply lock. Resolves to a function that releases
 * it, or to null if another tab holds it.
 */
function takeLock(conversationId: string): Promise<(() => void) | null> {
  if (!locks) return Promise.resolve(() => {})
  return new Promise((resolve) => {
    void locks.request(
      LOCK_PREFIX + conversationId,
      { ifAvailable: true },
      (lock) => {
        if (!lock) {
          resolve(null)
          return
        }
        // Held until the returned promise settles.
        return new Promise<void>((release) => resolve(release))
      },
    )
  })
}

export type ReplyState = {
  /** A reply is streaming into the Conversation, in this tab or another. */
  streaming: boolean
  /** This tab is streaming it, so it can stop it. */
  stoppable: boolean
}

/** Whether a reply is streaming into a Conversation, and from where. */
export function useReply(
  store: ConversationStore,
  conversationId: string | undefined,
): ReplyState {
  // Another tab saving a Conversation may mean it started or ended a reply.
  useEffect(() => {
    checkOtherTabs()
    return store.subscribe(checkOtherTabs)
  }, [store])
  const stoppable = useSyncExternalStore(
    subscribe,
    () => conversationId !== undefined && local.has(conversationId),
  )
  const streamingElsewhere = useSyncExternalStore(
    subscribe,
    () => conversationId !== undefined && elsewhere.has(conversationId),
  )
  return { streaming: stoppable || streamingElsewhere, stoppable }
}

/** Ends the reply streaming into a Conversation, keeping its text so far. */
export function stopReply(conversationId: string) {
  local.get(conversationId)?.abort(STOP)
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
  if (started.kind === "refused") {
    restoreDraft(draftKey(conversationId), content)
    if (started.signedOut) signInAgain(conversationPath(conversationId))
    return undefined
  }

  let id = conversationId
  let { release } = started
  if (!id) {
    // Locked before any Message is added, as an existing one is in `start`,
    // so no other tab can send into it meanwhile. A new id is never locked.
    id = store.create().id
    local.set(id, started.cancel)
    notify()
    release = (await takeLock(id)) ?? (() => {})
    if (!store.get(id)) {
      // Deleted in another tab while it was being locked.
      release()
      local.delete(id)
      notify()
      return undefined
    }
  }
  store.appendMessage(id, { author: "owner", content, status: "complete" })
  const reply = store.appendMessage(id, {
    author: "assistant",
    content: "",
    status: "streaming",
  })
  void finish(store, id, reply.id, { ...started, release })
  return id
}

function conversationPath(conversationId: string | undefined): string {
  return conversationId ? `/?conversation=${conversationId}` : "/"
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
  if (started.kind === "refused") {
    if (started.signedOut) signInAgain(conversationPath(conversationId))
    return
  }
  store.updateMessage(conversationId, failed.id, {
    content: "",
    status: "streaming",
    error: undefined,
  })
  void finish(store, conversationId, failed.id, started)
}

/** Only Messages that make sense to the model: no failed or empty replies. */
function relayable(messages: Message[]): ChatMessage[] {
  return messages
    .filter((m) => m.status !== "error" && m.content !== "")
    .map(({ author, content }) => ({ author, content }))
}

type Events = AsyncGenerator<ChatStreamEvent>

/** A reply the server has agreed to give. */
type Streaming = {
  /** Aborted to stop the reply, with STOP or DELETED as the reason. */
  cancel: AbortController
  /** Releases the Conversation's reply lock. */
  release: () => void
  events: Events
}

type Started =
  | ({ kind: "started" } & Streaming)
  | { kind: "refused"; signedOut: boolean }

/**
 * Takes the Conversation's reply lock and asks the server for a reply, before
 * anything is added to the Conversation: an expired session, another tab's
 * reply or a Stop this early leaves it untouched. A server that can't be
 * reached still starts the reply, so that it fails visibly, with Retry.
 */
async function start(
  conversationId: string | undefined,
  messages: ChatMessage[],
): Promise<Started> {
  const cancel = new AbortController()
  let release: (() => void) | null = null
  const refuse = (signedOut: boolean): Started => {
    release?.()
    if (conversationId && local.get(conversationId) === cancel) {
      local.delete(conversationId)
      notify()
    }
    return { kind: "refused", signedOut }
  }

  if (conversationId) {
    if (local.has(conversationId) || elsewhere.has(conversationId)) {
      return { kind: "refused", signedOut: false }
    }
    local.set(conversationId, cancel)
    notify()
    release = await takeLock(conversationId)
    if (!release) {
      checkOtherTabs()
      return refuse(false)
    }
  }

  let events: Events
  try {
    const opened = await openReply(messages, cancel.signal)
    // An expired or invalid token: 403 from this backend, 401 without one.
    if (opened.status === 401 || opened.status === 403) return refuse(true)
    events = opened.status === 200 ? opened.events : noReply()
  } catch {
    if (cancel.signal.aborted) return refuse(false)
    events = noReply()
  }
  // A new Conversation is locked once it has an id, in `sendMessage`.
  return { kind: "started", cancel, release: release ?? (() => {}), events }
}

/** The events of a reply the server did not give. */
async function* noReply(): Events {
  yield { type: "error", kind: "connection_error" }
}

/** Streams the reply into its Message, then saves how it ended. */
async function finish(
  store: ConversationStore,
  conversationId: string,
  replyId: string,
  { cancel, release, events }: Streaming,
) {
  // Deleting the Conversation cancels its reply, so no more tokens are spent.
  const unsubscribe = store.subscribe(() => {
    if (!store.get(conversationId)) cancel.abort(DELETED)
  })

  let ending: Ending
  try {
    ending = await read(store, conversationId, replyId, events)
  } catch {
    ending =
      cancel.signal.reason === STOP
        ? { status: "stopped" }
        : { status: "error", error: "connection" }
  } finally {
    unsubscribe()
  }

  // Let go of the lock first, so other tabs see the reply end along with it.
  release()
  if (!cancel.signal.aborted || cancel.signal.reason === STOP) {
    store.updateMessage(conversationId, replyId, {
      status: ending.status,
      ...(ending.status === "error" ? { error: ending.error } : {}),
    })
  }
  local.delete(conversationId)
  notify()
}

type Ending =
  | { status: "complete" | "stopped" }
  | { status: "error"; error: ReplyError }

async function read(
  store: ConversationStore,
  conversationId: string,
  replyId: string,
  events: Events,
): Promise<Ending> {
  let text = ""
  for await (const event of events) {
    if (event.type === "delta") {
      text += event.text
      store.updateMessage(conversationId, replyId, { content: text })
    } else if (event.type === "done") {
      return { status: "complete" }
    } else {
      return {
        status: "error",
        error: event.kind === "provider_error" ? "provider" : "connection",
      }
    }
  }
  // The connection closed before the server said the reply was over.
  return { status: "error", error: "connection" }
}
