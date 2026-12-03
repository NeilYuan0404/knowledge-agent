import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useState,
  useSyncExternalStore,
} from "react"

import {
  type Conversation,
  type ConversationStore,
  openConversationStore,
} from "@/lib/conversationStore"

const StoreContext = createContext<ConversationStore | null>(null)

// One store per page, however often the provider mounts.
let opening: Promise<ConversationStore> | null = null

/** Opens the browser's Conversation store, rendering children once it's ready. */
export function ConversationStoreProvider({
  children,
}: {
  children: ReactNode
}) {
  const [store, setStore] = useState<ConversationStore | null>(null)
  useEffect(() => {
    let cancelled = false
    opening ??= openConversationStore()
    void opening.then((opened) => {
      if (!cancelled) setStore(opened)
    })
    return () => {
      cancelled = true
    }
  }, [])
  if (!store) return null
  return <StoreContext.Provider value={store}>{children}</StoreContext.Provider>
}

export function useConversationStore(): ConversationStore {
  const store = useContext(StoreContext)
  if (!store) throw new Error("No ConversationStoreProvider")
  return store
}

/** Every Conversation, most recently active first. */
export function useConversationList(): Conversation[] {
  const store = useConversationStore()
  return useSyncExternalStore(store.subscribe, store.list)
}

export function useConversation(id: string | undefined) {
  const store = useConversationStore()
  return useSyncExternalStore(store.subscribe, () =>
    id ? store.get(id) : undefined,
  )
}

/** False when Conversations will be lost on reload. */
export function useStorePersistent(): boolean {
  const store = useConversationStore()
  return useSyncExternalStore(store.subscribe, () => store.persistent)
}
