/**
 * All Conversation persistence in the browser (ADR 0002). Nothing else in the
 * UI reads or writes Conversations except through this module.
 *
 * Every Conversation is loaded into memory when the store opens, so reads are
 * synchronous and React can subscribe to them. Each write updates memory at
 * once and is then saved to IndexedDB; other tabs are told which
 * Conversation changed, so they read it again. If IndexedDB cannot be opened (some
 * private windows) or a save fails, the store keeps working in memory only and
 * `persistent` turns false, so the UI can warn that nothing will be kept.
 */

export type Author = "owner" | "assistant"

/**
 * Where a Message stands. A reply is saved as "streaming" while it arrives,
 * with its text saved in batches (and whatever is waiting saved when the page
 * is hidden or closed). One left "streaming" by a reload or a closed tab is
 * shown as stopped: see `lib/replies.ts`, which knows whether a tab is still
 * streaming it.
 */
export type MessageStatus = "complete" | "streaming" | "stopped" | "error"

/**
 * Why a reply failed: the model provider failed or timed out, or the server
 * could not be reached (or gave no reply).
 */
export type ReplyError = "provider" | "connection"

// Phase 2 adds an optional `citations` field: old Messages simply lack it.
export type Message = {
  id: string
  author: Author
  content: string
  /** ISO 8601. */
  createdAt: string
  status: MessageStatus
  /** Set while `status` is "error"; Messages saved before it existed lack it. */
  error?: ReplyError
  /**
   * ISO 8601: the last time the Message changed, which decides whose copy of
   * it wins when tabs' changes are merged. Messages saved before it existed
   * lack it: their `createdAt` stands in.
   */
  updatedAt?: string
}

export type Conversation = {
  id: string
  /** Derived from the first owner Message until the owner renames it. */
  title: string
  /** ISO 8601. */
  createdAt: string
  /** ISO 8601: the last time a Message was added or changed. */
  updatedAt: string
  messages: Message[]
}

export type NewMessage = Pick<Message, "author" | "content" | "status">

export type ConversationStore = {
  /** False when Conversations will be lost on reload. */
  readonly persistent: boolean
  /** Called after every change; returns an unsubscribe function. */
  subscribe(listener: () => void): () => void
  /** Most recently active first. The same array until something changes. */
  list(): Conversation[]
  get(id: string): Conversation | undefined
  create(): Conversation
  appendMessage(conversationId: string, message: NewMessage): Message
  /** Does nothing if the Conversation was deleted while its reply streamed. */
  updateMessage(
    conversationId: string,
    messageId: string,
    change: Partial<Pick<Message, "content" | "status" | "error">>,
  ): void
  rename(conversationId: string, title: string): void
  delete(conversationId: string): void
}

const DB_NAME = "knowledge-agent"
const DB_VERSION = 1
const CONVERSATIONS = "conversations"
const TITLE_LENGTH = 60
/** Give up on IndexedDB if opening it hangs, e.g. blocked by another tab. */
const OPEN_TIMEOUT_MS = 3000
/** How long a streaming reply's text may wait to be saved. */
const SAVE_DELAY_MS = 250

/** Opens the browser's store, falling back to memory only. */
export async function openConversationStore(): Promise<ConversationStore> {
  let db: IDBDatabase | null = null
  let saved: Conversation[] = []
  try {
    db = await openDatabase(OPEN_TIMEOUT_MS)
    saved = await request<Conversation[]>(
      db.transaction(CONVERSATIONS).objectStore(CONVERSATIONS).getAll(),
    )
  } catch {
    db?.close()
    db = null
  }
  return createStore(db, saved)
}

function createStore(
  initialDb: IDBDatabase | null,
  saved: Conversation[],
): ConversationStore {
  let db = initialDb
  const conversations = new Map(saved.map((c) => [c.id, c]))
  const listeners = new Set<() => void>()
  let sorted: Conversation[] | null = null
  /** Saves put off while a reply streams, by Conversation id. */
  const pending = new Map<string, ReturnType<typeof setTimeout>>()
  // Other tabs of the app say which Conversation they changed, so this tab
  // reads it again instead of later overwriting it with a stale copy.
  const otherTabs =
    db && "BroadcastChannel" in window ? new BroadcastChannel(DB_NAME) : null

  const changed = () => {
    sorted = null
    for (const listener of listeners) listener()
  }

  const stopPersisting = () => {
    if (!db) return
    db.close()
    db = null
    otherTabs?.close()
    changed()
  }
  // Save a streaming reply's latest text before the page goes away.
  const flushAll = () => {
    for (const id of [...pending.keys()]) flush(id)
  }
  window.addEventListener("pagehide", flushAll)
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") flushAll()
  })
  // A newer version of the app wants to upgrade the database.
  if (db) db.onversionchange = stopPersisting

  const write = (
    id: string,
    operation: (store: IDBObjectStore) => IDBRequest,
  ) => {
    if (!db) return
    try {
      // Read-write transactions on one object store run in the order they
      // were created, so the last change made is the last one saved.
      const transaction = db.transaction(CONVERSATIONS, "readwrite")
      operation(transaction.objectStore(CONVERSATIONS))
      transaction.oncomplete = () => otherTabs?.postMessage(id)
      transaction.onerror = transaction.onabort = stopPersisting
    } catch {
      stopPersisting()
    }
  }
  const flush = (id: string) => {
    clearTimeout(pending.get(id))
    pending.delete(id)
    const conversation = conversations.get(id)
    if (conversation) write(id, (store) => store.put(conversation))
  }
  /** `soon`: coalesce a burst of changes, such as a streaming reply's text. */
  const save = (conversation: Conversation, soon = false) => {
    conversations.set(conversation.id, conversation)
    if (!soon) flush(conversation.id)
    else if (!pending.has(conversation.id)) {
      pending.set(
        conversation.id,
        setTimeout(() => flush(conversation.id), SAVE_DELAY_MS),
      )
    }
    changed()
  }

  if (otherTabs) {
    otherTabs.onmessage = async ({ data: id }: MessageEvent<string>) => {
      if (!db) return
      try {
        const fresh = await request<Conversation | undefined>(
          db.transaction(CONVERSATIONS).objectStore(CONVERSATIONS).get(id),
        )
        // Read now, after the await: this tab may have changed it meanwhile.
        const local = conversations.get(id)
        if (!fresh) {
          // Deleted in another tab: that is final here too.
          clearTimeout(pending.get(id))
          pending.delete(id)
          conversations.delete(id)
        } else if (!local) {
          conversations.set(id, fresh)
        } else {
          const { merged, keptLocal } = merge(local, fresh)
          conversations.set(id, merged)
          // Messages only this tab had, or had a newer copy of: save them
          // alongside the other tab's change. (A pending save will anyway.)
          if (keptLocal && !pending.has(id)) {
            write(id, (store) => store.put(merged))
          }
        }
        changed()
      } catch {
        stopPersisting()
      }
    }
  }

  const getOrThrow = (id: string) => {
    const conversation = conversations.get(id)
    if (!conversation) throw new Error(`No Conversation ${id}`)
    return conversation
  }

  return {
    get persistent() {
      return db !== null
    },
    subscribe(listener) {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    list() {
      sorted ??= [...conversations.values()].sort((a, b) =>
        b.updatedAt.localeCompare(a.updatedAt),
      )
      return sorted
    },
    get(id) {
      return conversations.get(id)
    },
    create() {
      const now = timestamp()
      const conversation: Conversation = {
        id: randomId(),
        title: "",
        createdAt: now,
        updatedAt: now,
        messages: [],
      }
      save(conversation)
      return conversation
    },
    appendMessage(conversationId, newMessage) {
      const conversation = getOrThrow(conversationId)
      const now = timestamp()
      const message: Message = { id: randomId(), createdAt: now, ...newMessage }
      const isFirstOwnerMessage =
        message.author === "owner" &&
        !conversation.messages.some((m) => m.author === "owner")
      save({
        ...conversation,
        title:
          isFirstOwnerMessage && !conversation.title
            ? titleFrom(message.content)
            : conversation.title,
        updatedAt: now,
        messages: [...conversation.messages, message],
      })
      return message
    },
    updateMessage(conversationId, messageId, change) {
      const conversation = conversations.get(conversationId)
      if (!conversation) return
      const now = timestamp()
      save(
        {
          ...conversation,
          updatedAt: now,
          messages: conversation.messages.map((m) =>
            m.id === messageId ? { ...m, ...change, updatedAt: now } : m,
          ),
        },
        // Text alone is saved in batches; a new status is saved at once.
        change.status === undefined,
      )
    },
    rename(conversationId, title) {
      const conversation = conversations.get(conversationId)
      const trimmed = title.trim()
      if (!conversation || !trimmed) return
      save({ ...conversation, title: trimmed })
    },
    delete(conversationId) {
      if (!conversations.delete(conversationId)) return
      clearTimeout(pending.get(conversationId))
      pending.delete(conversationId)
      write(conversationId, (store) => store.delete(conversationId))
      changed()
    },
  }
}

/**
 * Combines this tab's copy of a Conversation with one another tab saved, so
 * neither tab's changes are lost: every Message from both and the other's
 * title. Where both have a Message, the copy changed last wins. Only the tab
 * streaming a reply changes it, and tabs share one clock, so that is the
 * reply's latest text and status. `keptLocal`: this tab's copy has Messages,
 * or versions of them, that the other's lacks.
 */
function merge(
  local: Conversation,
  other: Conversation,
): { merged: Conversation; keptLocal: boolean } {
  const messages = new Map(other.messages.map((m) => [m.id, m]))
  let keptLocal = false
  for (const m of local.messages) {
    const theirs = messages.get(m.id)
    if (!theirs || changedAt(m) > changedAt(theirs)) {
      messages.set(m.id, m)
      keptLocal = true
    }
  }
  const merged = {
    ...other,
    // ISO strings: the later one sorts last.
    updatedAt: [local.updatedAt, other.updatedAt].sort()[1],
    messages: [...messages.values()].sort((a, b) =>
      a.createdAt.localeCompare(b.createdAt),
    ),
  }
  return { merged, keptLocal }
}

function changedAt(message: Message): string {
  return message.updatedAt ?? message.createdAt
}

/** The first line of the first owner Message, shortened. */
function titleFrom(content: string): string {
  const line = content.trim().split("\n")[0].trim()
  return line.length > TITLE_LENGTH
    ? `${line.slice(0, TITLE_LENGTH - 1).trimEnd()}…`
    : line
}

/**
 * A random id. Not crypto.randomUUID(): that only exists on HTTPS or
 * localhost, and the app is also served over plain HTTP.
 */
function randomId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")
}

/**
 * Strictly increasing, so "most recently active" never ties, even for two
 * changes in the same millisecond.
 */
let lastTime = 0
function timestamp(): string {
  lastTime = Math.max(Date.now(), lastTime + 1)
  return new Date(lastTime).toISOString()
}

/** Rejects if opening takes longer than `timeoutMs`, e.g. while blocked. */
function openDatabase(timeoutMs: number): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open(DB_NAME, DB_VERSION)
    opening.onupgradeneeded = () => {
      opening.result.createObjectStore(CONVERSATIONS, { keyPath: "id" })
    }
    let timedOut = false
    const timer = setTimeout(() => {
      timedOut = true
      reject(new Error("Opening IndexedDB timed out"))
    }, timeoutMs)
    opening.onsuccess = () => {
      clearTimeout(timer)
      // Opened too late to be used: let go of it.
      if (timedOut) opening.result.close()
      else resolve(opening.result)
    }
    opening.onerror = () => {
      clearTimeout(timer)
      reject(opening.error)
    }
  })
}

function request<T>(req: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}
