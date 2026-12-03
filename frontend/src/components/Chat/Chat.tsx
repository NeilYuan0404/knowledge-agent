import { useNavigate } from "@tanstack/react-router"
import { SendHorizontal } from "lucide-react"
import { type KeyboardEvent, useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import {
  useConversation,
  useConversationStore,
  useIsPersistent,
} from "@/hooks/useConversations"
import type { Message } from "@/lib/conversationStore"
import { sendMessage, useReply } from "@/lib/replies"
import { cn } from "@/lib/utils"

/** One Conversation, or a new one when `conversationId` is not given. */
export function Chat({ conversationId }: { conversationId?: string }) {
  const store = useConversationStore()
  const conversation = useConversation(conversationId)
  const persistent = useIsPersistent()
  const reply = useReply(conversationId)
  const navigate = useNavigate()
  const [draft, setDraft] = useState("")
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
    if (!content || reply.streaming) return
    setDraft("")
    const id = conversation?.id ?? store.create().id
    void sendMessage(store, id, content)
    if (!conversation) {
      void navigate({ to: "/", search: { conversation: id }, replace: true })
    }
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

  const streamingId = reply.streaming
    ? messages[messages.length - 1]?.id
    : undefined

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
        {messages.map((message) => (
          <MessageBubble
            key={message.id}
            message={message}
            streaming={message.id === streamingId}
          />
        ))}
        {reply.error && (
          <div
            role="alert"
            className="rounded-lg border border-destructive/50 px-4 py-2 text-destructive"
          >
            {reply.error}
          </div>
        )}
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
        <Button
          type="submit"
          size="icon"
          aria-label="Send"
          disabled={reply.streaming || !draft.trim()}
        >
          <SendHorizontal />
        </Button>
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

function MessageBubble({
  message,
  streaming,
}: {
  message: Message
  streaming: boolean
}) {
  const note =
    streaming || message.status === "complete"
      ? null
      : message.status === "stopped"
        ? "Stopped"
        : "This reply failed."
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
      {note && (
        <p
          data-testid="message-status"
          className="mt-1 text-muted-foreground text-xs"
        >
          {note}
        </p>
      )}
    </div>
  )
}
