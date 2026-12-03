/**
 * Which Conversations other tabs of the app are streaming a reply into, so
 * that every tab can tell a reply still arriving from one cut off, and not
 * send into a Conversation another tab is streaming into.
 *
 * A tab streaming a reply says so on a BroadcastChannel, says it again every
 * HEARTBEAT_MS, and says when the reply ends (or the page goes away). Other
 * tabs count the reply as streaming until it ends or EXPIRY_MS pass without
 * a heartbeat: that is how a crashed tab is noticed. A tab that opens asks
 * the others what they are streaming.
 *
 * This is not a lock: two tabs sending into one Conversation within a few
 * milliseconds of each other can both start a reply. The store keeps both.
 */

const CHANNEL = "knowledge-agent:replies"
const HEARTBEAT_MS = 1000
const EXPIRY_MS = 3 * HEARTBEAT_MS
/** How long a tab that just opened waits for the others to answer. */
const SETTLE_MS = 300

type Note =
  | { kind: "streaming" | "ended"; tab: string; conversationId: string }
  | { kind: "asking" }

/** Tells this tab's notes from the others'. Not a secret. */
const tab = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
/** Conversations this tab is streaming into. */
const mine = new Set<string>()
/** By Conversation, the other tabs streaming into it and when each expires. */
const theirs = new Map<string, Map<string, number>>()
const listeners = new Set<() => void>()
/** False until other tabs have had time to say what they are streaming. */
let settled = false
/** Undefined until opened; null where BroadcastChannel isn't available. */
let channel: BroadcastChannel | null | undefined
let heartbeat: ReturnType<typeof setInterval> | undefined
let sweep: ReturnType<typeof setInterval> | undefined

function notify() {
  for (const listener of listeners) listener()
}

function post(note: Note) {
  channel?.postMessage(note)
}

/** Joins the other tabs, once per page. */
export function watchOtherTabs() {
  if (channel !== undefined) return
  if (!("BroadcastChannel" in globalThis)) {
    channel = null
    settled = true
    return
  }
  channel = new BroadcastChannel(CHANNEL)
  channel.onmessage = ({ data }: MessageEvent<Note>) => receive(data)
  post({ kind: "asking" })
  setTimeout(() => {
    settled = true
    notify()
  }, SETTLE_MS)
  window.addEventListener("pagehide", () => {
    for (const conversationId of mine) {
      post({ kind: "ended", tab, conversationId })
    }
  })
}

function receive(note: Note) {
  if (note.kind === "asking") {
    for (const conversationId of mine) {
      post({ kind: "streaming", tab, conversationId })
    }
    return
  }
  const tabs = theirs.get(note.conversationId)
  if (note.kind === "streaming") {
    if (tabs) tabs.set(note.tab, Date.now() + EXPIRY_MS)
    else {
      theirs.set(
        note.conversationId,
        new Map([[note.tab, Date.now() + EXPIRY_MS]]),
      )
      notify()
    }
    sweep ??= setInterval(forgetSilentTabs, HEARTBEAT_MS)
  } else if (tabs?.delete(note.tab) && tabs.size === 0) {
    theirs.delete(note.conversationId)
    notify()
  }
}

/** Forgets tabs that stopped saying they are streaming, e.g. crashed ones. */
function forgetSilentTabs() {
  const now = Date.now()
  let changed = false
  for (const [conversationId, tabs] of theirs) {
    for (const [other, expires] of tabs) {
      if (expires <= now) tabs.delete(other)
    }
    if (tabs.size === 0) {
      theirs.delete(conversationId)
      changed = true
    }
  }
  if (theirs.size === 0) {
    clearInterval(sweep)
    sweep = undefined
  }
  if (changed) notify()
}

/** Tells other tabs this tab is streaming a reply into the Conversation. */
export function announceReply(conversationId: string) {
  watchOtherTabs()
  mine.add(conversationId)
  post({ kind: "streaming", tab, conversationId })
  heartbeat ??= setInterval(() => {
    for (const id of mine) post({ kind: "streaming", tab, conversationId: id })
  }, HEARTBEAT_MS)
}

/** Tells other tabs this tab's reply into the Conversation has ended. */
export function announceReplyEnded(conversationId: string) {
  if (!mine.delete(conversationId)) return
  post({ kind: "ended", tab, conversationId })
  if (mine.size === 0) {
    clearInterval(heartbeat)
    heartbeat = undefined
  }
}

export function isStreamingElsewhere(conversationId: string): boolean {
  return theirs.has(conversationId)
}

/** Whether other tabs have had time to say what they are streaming. */
export function isSettled(): boolean {
  return settled
}

export function subscribePresence(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}
