/**
 * All Conversation persistence in the browser (ADR 0002). Nothing else in the
 * UI reads or writes Conversations except through this module.
 *
 * Every Conversation is loaded into memory when the store opens, so reads are
 * synchronous and React can subscribe to them. Each write updates memory at
 * once and is then saved to IndexedDB. If IndexedDB cannot be opened (some
 * private windows) or a save fails, the store keeps working in memory only and
 * `persistent` turns false, so the UI can warn that nothing will be kept.
 */

export type Author = "owner" | "assistant"

/**
 * How a Message ended. A reply is saved as "stopped" while it streams, so one
 * cut off by a reload or a closed tab keeps its partial text, marked stopped.
 */
export type MessageStatus = "complete" | "stopped" | "error"

// Phase 2 adds an optional `citations` field: old Messages simply lack it.
export type Message = {
  id: string
  author: Author
  content: string
  /** ISO 8601. */
  createdAt: string
  status: MessageStatus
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
    change: Partial<Pick<Message, "content" | "status">>,
  ): void
  rename(conversationId: string, title: string): void
  delete(conversationId: string): void
}

const DB_NAME = "knowledge-agent"
const DB_VERSION = 1
const CONVERSATIONS = "conversations"
const TITLE_LENGTH = 60

/** Opens the browser's store, falling back to memory only. */
export async function openConversationStore(): Promise<ConversationStore> {
  let db: IDBDatabase | null = null
  let saved: Conversation[] = []
  try {
    db = await openDatabase()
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

  const changed = () => {
    sorted = null
    for (const listener of listeners) listener()
  }

  const write = (operation: (store: IDBObjectStore) => IDBRequest) => {
    if (!db) return
    try {
      // Read-write transactions on one object store run in the order they
      // were created, so the last change made is the last one saved.
      const transaction = db.transaction(CONVERSATIONS, "readwrite")
      operation(transaction.objectStore(CONVERSATIONS))
      transaction.onerror = transaction.onabort = stopPersisting
    } catch {
      stopPersisting()
    }
  }
  const save = (conversation: Conversation) => {
    conversations.set(conversation.id, conversation)
    write((store) => store.put(conversation))
    changed()
  }
  const stopPersisting = () => {
    if (!db) return
    db.close()
    db = null
    changed()
  }

  const require = (id: string) => {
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
      const conversation = require(conversationId)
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
      save({
        ...conversation,
        updatedAt: timestamp(),
        messages: conversation.messages.map((m) =>
          m.id === messageId ? { ...m, ...change } : m,
        ),
      })
    },
    rename(conversationId, title) {
      const trimmed = title.trim()
      if (!trimmed) return
      save({ ...require(conversationId), title: trimmed })
    },
    delete(conversationId) {
      if (!conversations.delete(conversationId)) return
      write((store) => store.delete(conversationId))
      changed()
    },
  }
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

function openDatabase(): Promise<IDBDatabase> {
  const opening = indexedDB.open(DB_NAME, DB_VERSION)
  opening.onupgradeneeded = () => {
    opening.result.createObjectStore(CONVERSATIONS, { keyPath: "id" })
  }
  return request(opening)
}

function request<T>(req: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}
