import { useNavigate } from "@tanstack/react-router"
import { RotateCcw, SendHorizontal, Square } from "lucide-react"
import { type KeyboardEvent, useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import {
  useConversation,
  useConversationStore,
  useIsPersistent,
} from "@/hooks/useConversations"
import type { Message } from "@/lib/conversationStore"
import { draftKey, useDraft } from "@/lib/drafts"
import {
  type ReplyState,
  retryReply,
  sendMessage,
  stopReply,
  useReply,
} from "@/lib/replies"
import { cn } from "@/lib/utils"

/** One Conversation, or a new one when `conversationId` is not given. */
export function Chat({ conversationId }: { conversationId?: string }) {
  const store = useConversationStore()
  const conversation = useConversation(conversationId)
  const persistent = useIsPersistent()
  const reply = useReply(store, conversationId)
  const navigate = useNavigate()
  // Kept per Conversation, so it survives a reload or signing in again.
  const [draft, setDraft] = useDraft(draftKey(conversationId))
  // A first Message waiting for the server, before its Conversation exists.
  const [starting, setStarting] = useState(false)
  const bottomRef = useRef<HTMLDivElement>(null)
  const messages = conversation?.messages ?? []

  // A link to a Conversation that was deleted, or never existed here.
  const missing = conversationId !== undefined && !conversation
  useEffect(() => {
    if (missing) void navigate({ to: "/", search: {}, replace: true })
  }, [missing, navigate])

  // biome-ignore lint/correctness/useExhaustiveDependencies: scroll on every new text
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" })
  }, [messages])

  function send() {
    const content = draft.trim()
    if (!content || reply.streaming || starting) return
    setDraft("")
    if (!conversation) setStarting(true)
    void sendMessage(store, conversation?.id, content).then((id) => {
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
      <div className="flex-1 space-y-4 overflow-y-auto">
        {messages.length === 0 && (
          <p className="pt-12 text-center text-muted-foreground">
            Ask anything to start a Conversation.
          </p>
        )}
        {messages.map((message, index) => (
          <MessageBubble
            key={message.id}
            message={message}
            reply={reply}
            // Only the last Message can be arriving: an earlier one left
            // "streaming" was cut off.
            arriving={
              index === messages.length - 1 &&
              message.status === "streaming" &&
              reply.streaming
            }
            onRetry={
              index === messages.length - 1 && conversation
                ? () => void retryReply(store, conversation.id)
                : undefined
            }
          />
        ))}
        <div ref={bottomRef} />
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
        Conversations live only in this browser. Clearing site data deletes any
        you haven't exported.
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
  reply,
  arriving,
  onRetry,
}: {
  message: Message
  reply: ReplyState
  arriving: boolean
  /** Given only for the Conversation's last Message. */
  onRetry?: () => void
}) {
  const failed = message.status === "error"
  // A reply left "streaming" that no tab is streaming was cut off.
  const note =
    message.status === "complete" || arriving
      ? null
      : failed
        ? message.error
          ? errorText[message.error]
          : "This reply failed."
        : "Stopped"
  return (
    <div
      className={cn(
        "max-w-[85%]",
        message.author === "owner" ? "ml-auto" : "mr-auto",
      )}
    >
      {(message.content || !note) && (
        <div
          data-testid={`${message.author}-message`}
          className={cn(
            "whitespace-pre-wrap break-words rounded-lg px-4 py-2",
            message.author === "owner"
              ? "bg-primary text-primary-foreground"
              : "bg-muted",
          )}
        >
          {message.content}
        </div>
      )}
      {note && !failed && (
        <p
          data-testid="message-status"
          className="mt-1 text-muted-foreground text-xs"
        >
          {note}
        </p>
      )}
      {note && failed && (
        <div
          role="alert"
          data-testid="message-status"
          className="flex items-center gap-3 rounded-lg border border-destructive/50 px-4 py-2 text-destructive text-sm"
        >
          <span className="flex-1">{note}</span>
          {onRetry && !reply.streaming && (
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
