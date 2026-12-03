import { useCallback, useSyncExternalStore } from "react"

/**
 * What the owner has typed but not sent, per Conversation ("new" for a new
 * one). Kept in sessionStorage, so it survives a reload and a trip to the
 * login page, and stays in this tab.
 */

const PREFIX = "knowledge-agent:draft:"

/** The key of a Conversation's draft; no id means a new Conversation. */
export function draftKey(conversationId: string | undefined): string {
  return conversationId ?? "new"
}
/** Used when sessionStorage can't be (some private windows). */
const memory = new Map<string, string>()
const listeners = new Set<() => void>()

export function getDraft(key: string): string {
  try {
    return sessionStorage.getItem(PREFIX + key) ?? ""
  } catch {
    return memory.get(key) ?? ""
  }
}

export function setDraft(key: string, text: string) {
  try {
    if (text) sessionStorage.setItem(PREFIX + key, text)
    else sessionStorage.removeItem(PREFIX + key)
  } catch {
    memory.set(key, text)
  }
  for (const listener of listeners) listener()
}

/** Puts unsent text back, ahead of anything typed since. */
export function restoreDraft(key: string, text: string) {
  const current = getDraft(key)
  setDraft(key, current ? `${text}\n\n${current}` : text)
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function useDraft(key: string): [string, (text: string) => void] {
  const draft = useSyncExternalStore(subscribe, () => getDraft(key))
  const set = useCallback((text: string) => setDraft(key, text), [key])
  return [draft, set]
}
