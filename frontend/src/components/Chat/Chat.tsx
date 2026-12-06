import { useNavigate } from "@tanstack/react-router"
import { RotateCcw, SendHorizontal, Square } from "lucide-react"
import {
  type KeyboardEvent,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react"
import Markdown from "react-markdown"

import { Button } from "@/components/ui/button"
import {
  useConversation,
  useConversationStore,
  useIsPersistent,
} from "@/hooks/useConversations"
import type { Message } from "@/lib/conversationStore"
import { draftKey, useDraft } from "@/lib/drafts"
import { retryReply, sendMessage, stopReply, useReply } from "@/lib/replies"
import { cn } from "@/lib/utils"

const followDistance = 32

/** One Conversation, or a new one when `conversationId` is not given. */
export function Chat({ conversationId }: { conversationId?: string }) {
  const store = useConversationStore()
  const conversation = useConversation(conversationId)
  const persistent = useIsPersistent()
  const reply = useReply(conversationId)
  const navigate = useNavigate()
  // Kept per Conversation, so it survives a reload or signing in again.
  const [draft, setDraft] = useDraft(draftKey(conversationId))
  // A first Message waiting for the server, before its Conversation exists.
  const [starting, setStarting] = useState(false)
  const messagePane = useRef<HTMLDivElement>(null)
  const followsLatest = useRef(true)
  const mounted = useRef(true)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])
  const messages = conversation?.messages ?? []

  // A link to a Conversation that was deleted, or never existed here.
  const missing = conversationId !== undefined && !conversation
  useEffect(() => {
    if (missing) void navigate({ to: "/", search: {}, replace: true })
  }, [missing, navigate])

  // biome-ignore lint/correctness/useExhaustiveDependencies: measure after messages change the pane's height
  useLayoutEffect(() => {
    const pane = messagePane.current
    if (pane && followsLatest.current) pane.scrollTop = pane.scrollHeight
  }, [messages])

  function send() {
    const content = draft.trim()
    if (!content || reply.streaming || starting) return
    setDraft("")
    if (!conversation) setStarting(true)
    void sendMessage(store, conversation?.id, content).then((id) => {
      if (!mounted.current) return // The owner has moved on.
      setStarting(false)
      if (id && !conversation) {
        void navigate({ to: "/", search: { conversation: id }, replace: true })
      }
    })
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault()
      send()
    }
  }

  return (
    <div className="flex h-[calc(100svh-10rem)] flex-col gap-4">
      {!persistent && (
        <div
          role="status"
          data-testid="storage-warning"
          className="rounded-lg border border-amber-500/50 px-4 py-2 text-amber-700 text-sm dark:text-amber-400"
        >
          This browser isn't letting the app save Conversations, so changes from
          now on will be lost when you reload or close the page.
        </div>
      )}
      <div
        ref={messagePane}
        data-testid="message-pane"
        className="flex-1 space-y-4 overflow-y-auto"
        onScroll={(event) => {
          const { scrollHeight, clientHeight, scrollTop } = event.currentTarget
          followsLatest.current =
            scrollHeight - clientHeight - scrollTop <= followDistance
        }}
      >
        {messages.length === 0 && (
          <p className="pt-12 text-center text-muted-foreground">
            Ask anything to start a Conversation.
          </p>
        )}
        {messages.map((message, index) => {
          const last = index === messages.length - 1
          return (
            <MessageBubble
              key={message.id}
              message={message}
              // Only the last Message can be arriving: an earlier one left
              // "streaming" was cut off.
              arriving={
                last &&
                message.status === "streaming" &&
                (reply.streaming || !reply.settled)
              }
              onRetry={
                last && conversation && !reply.streaming
                  ? () => void retryReply(store, conversation.id)
                  : undefined
              }
            />
          )
        })}
      </div>
      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          send()
        }}
      >
        <textarea
          data-testid="composer"
          aria-label="Message"
          placeholder="Message (Enter to send, Shift+Enter for a new line)"
          rows={2}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
          className="flex-1 resize-none rounded-md border border-input bg-transparent px-3 py-2 text-base shadow-xs outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30 md:text-sm"
        />
        {reply.stoppable && conversationId ? (
          <Button
            type="button"
            size="icon"
            variant="outline"
            aria-label="Stop"
            onClick={() => stopReply(conversationId)}
          >
            <Square />
          </Button>
        ) : (
          <Button
            type="submit"
            size="icon"
            aria-label="Send"
            disabled={reply.streaming || starting || !draft.trim()}
          >
            <SendHorizontal />
          </Button>
        )}
      </form>
      <p
        data-testid="storage-notice"
        className="-mt-2 text-center text-muted-foreground text-xs"
      >
        Conversations are saved only in this browser. Clearing this site's data
        deletes them.
      </p>
    </div>
  )
}

const errorText = {
  provider: "The model provider failed to reply.",
  connection: "Could not get a reply from the server.",
}

function MessageBubble({
  message,
  arriving,
  onRetry,
}: {
  message: Message
  /** Still streaming in, here or in another tab. */
  arriving: boolean
  /** Given when the Message is a failed reply that can be retried now. */
  onRetry?: () => void
}) {
  const error =
    message.status === "error"
      ? message.error
        ? errorText[message.error]
        : "This reply failed."
      : null
  // A reply left "streaming" that no tab is streaming was cut off.
  const stopped =
    message.status === "stopped" ||
    (message.status === "streaming" && !arriving)
  return (
    <div
      className={cn(
        "max-w-[85%]",
        message.author === "owner" ? "ml-auto" : "mr-auto",
      )}
    >
      {(message.content || arriving || message.status === "complete") && (
        <div
          data-testid={`${message.author}-message`}
          className={cn(
            "wrap-anywhere rounded-lg px-4 py-2",
            message.author === "owner"
              ? "whitespace-pre-wrap bg-primary text-primary-foreground"
              : "chat-markdown bg-muted",
          )}
        >
          {message.author === "owner" ? (
            message.content
          ) : (
            <Markdown skipHtml disallowedElements={["img"]}>
              {message.content}
            </Markdown>
          )}
        </div>
      )}
      {stopped && (
        <p
          data-testid="message-status"
          className="mt-1 text-muted-foreground text-xs"
        >
          Stopped
        </p>
      )}
      {error && (
        <div
          role="alert"
          data-testid="message-status"
          className="flex items-center gap-3 rounded-lg border border-destructive/50 px-4 py-2 text-destructive text-sm"
        >
          <span className="flex-1">{error}</span>
          {onRetry && (
            <Button type="button" size="sm" variant="outline" onClick={onRetry}>
              <RotateCcw />
              Retry
            </Button>
          )}
        </div>
      )}
    </div>
  )
}
