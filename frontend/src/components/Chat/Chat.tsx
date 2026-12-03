import { SendHorizontal } from "lucide-react"
import { type KeyboardEvent, useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import { type Author, streamReply } from "@/lib/chatStream"
import { cn } from "@/lib/utils"

type Message = { id: string; author: Author; content: string }

// A counter, not crypto.randomUUID(): that only exists on HTTPS or localhost.
let lastId = 0
const newMessage = (author: Author, content: string): Message => ({
  id: String(++lastId),
  author,
  content,
})

const last = <T,>(items: T[]): T | undefined => items[items.length - 1]

/**
 * One Conversation, held in memory only: it is lost on reload until
 * Conversations are kept in the browser.
 */
export function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [draft, setDraft] = useState("")
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  // biome-ignore lint/correctness/useExhaustiveDependencies: scroll on every new text
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" })
  }, [messages])

  async function send() {
    const content = draft.trim()
    if (!content || streaming) return
    const conversation = [...messages, newMessage("owner", content)]
    setMessages([...conversation, newMessage("assistant", "")])
    setDraft("")
    setError(null)
    setStreaming(true)

    const appendToReply = (text: string) =>
      setMessages((current) => {
        const reply = last(current)
        if (reply?.author !== "assistant") return current
        return [
          ...current.slice(0, -1),
          { ...reply, content: reply.content + text },
        ]
      })
    const dropEmptyReply = () =>
      setMessages((current) =>
        last(current)?.content === "" ? current.slice(0, -1) : current,
      )

    try {
      for await (const event of streamReply(
        conversation.map(({ author, content }) => ({ author, content })),
      )) {
        if (event.type === "delta") appendToReply(event.text)
        if (event.type === "error") {
          dropEmptyReply()
          setError("The model provider failed to reply. Please try again.")
        }
      }
    } catch {
      dropEmptyReply()
      setError("Could not reach the server. Please try again.")
    } finally {
      setStreaming(false)
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault()
      void send()
    }
  }

  return (
    <div className="flex h-[calc(100svh-10rem)] flex-col gap-4">
      <div className="flex-1 space-y-4 overflow-y-auto">
        {messages.length === 0 && (
          <p className="pt-12 text-center text-muted-foreground">
            Ask anything to start a Conversation.
          </p>
        )}
        {messages.map((message) => (
          <div
            key={message.id}
            data-testid={`${message.author}-message`}
            className={cn(
              "max-w-[85%] whitespace-pre-wrap break-words rounded-lg px-4 py-2",
              message.author === "owner"
                ? "ml-auto bg-primary text-primary-foreground"
                : "bg-muted",
            )}
          >
            {message.content}
          </div>
        ))}
        {error && (
          <div
            role="alert"
            className="rounded-lg border border-destructive/50 px-4 py-2 text-destructive"
          >
            {error}
          </div>
        )}
        <div ref={bottomRef} />
      </div>
      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          void send()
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
          disabled={streaming || !draft.trim()}
        >
          <SendHorizontal />
        </Button>
      </form>
    </div>
  )
}
