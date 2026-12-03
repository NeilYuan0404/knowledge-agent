import { createFileRoute } from "@tanstack/react-router"
import { z } from "zod"

import { Chat } from "@/components/Chat/Chat"

const searchSchema = z.object({
  /** The open Conversation; none for a new one. */
  conversation: z.string().optional().catch(undefined),
})

export const Route = createFileRoute("/_layout/")({
  component: ChatPage,
  validateSearch: searchSchema,
  head: () => ({
    meta: [
      {
        title: "Chat - Knowledge Agent",
      },
    ],
  }),
})

function ChatPage() {
  const { conversation } = Route.useSearch()
  // A fresh Chat per Conversation, so a draft never follows the owner across.
  return <Chat key={conversation ?? "new"} conversationId={conversation} />
}
